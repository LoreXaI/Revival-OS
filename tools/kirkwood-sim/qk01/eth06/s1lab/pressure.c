// SPDX-License-Identifier: GPL-3.0-or-later
/* Separate host executable. Only AF_ALG child sockets owned by this process. */
#define main original_suite
#include "test.c"
#undef main
#include <errno.h>

extern ssize_t __real_sendmsg(int, const struct msghdr *, int);
extern ssize_t __real_recv(int, void *, size_t, int);
enum trial { INTERRUPT_SEND, INTERRUPT_RECV, REDUCED };
static enum trial trial;
static size_t sends, receives, target, requested;
static int capacity;
static ssize_t result;

ssize_t __wrap_sendmsg(int fd, const struct msghdr *msg, int flags)
{
    size_t i = ++sends;
    CHECK(flags == (MSG_DONTWAIT | MSG_NOSIGNAL));
    if (i == 1 && (lab.layout == IOV || lab.layout == IOV_FIRST128)) {
        CHECK(msg->msg_iovlen == 4 && msg->msg_iov[0].iov_len == PREFIX);
        CHECK(msg->msg_iov[1].iov_len == 64 && msg->msg_iov[2].iov_len == 16);
        CHECK(msg->msg_iov[3].iov_len == batch - 144);
    } else {
        CHECK(msg->msg_iovlen == 1);
    }
    if (i != target)
        return __real_sendmsg(fd, msg, flags);
    for (size_t j=0; j<msg->msg_iovlen; ++j)
        requested += msg->msg_iov[j].iov_len;
    if (trial == INTERRUPT_SEND) {
        errno = EINTR;
        return -1;
    }
    if (trial == REDUCED) {
        int wanted = 4096;
        socklen_t len = sizeof(capacity);
        CHECK(!setsockopt(fd, SOL_SOCKET, SO_SNDBUF, &wanted, sizeof(wanted)));
        CHECK(!getsockopt(fd, SOL_SOCKET, SO_SNDBUF, &capacity, &len));
        CHECK(capacity > 0 && (size_t)capacity < requested);
    }
    result = __real_sendmsg(fd, msg, flags);
    return result;
}

ssize_t __wrap_recv(int fd, void *data, size_t len, int flags)
{
    ++receives;
    if (trial == INTERRUPT_RECV && receives == target) {
        errno = EINTR;
        return -1;
    }
    return __real_recv(fd, data, len, flags);
}

int main(void)
{
    const char *names[] = {"direct", "split144", "iov", "iov_first128"};
    const char *tests[] = {"send_eintr", "recv_eintr", "limited_sndbuf"};
    const size_t caps[] = {122880, 130560, 131040, 131072, 131216, 135168};
    puts("mode,batch_B,test,target_op,send,recv,requested_B,sndbuf_B,sent_B,outcome");
    for (lab.layout=DIRECT; lab.layout<=IOV_FIRST128; ++lab.layout)
        for (size_t b=0; b<sizeof(caps)/sizeof(caps[0]); ++b) {
            if (lab.layout == IOV_FIRST128 && caps[b] != 131216) continue;
            lab.batch = batch = caps[b];
            for (trial=INTERRUPT_SEND; trial<=REDUCED; ++trial) {
                sends = receives = requested = capacity = 0;
                result = -1;
                target = trial == REDUCED && lab.layout == SPLIT144 ? 2 : 1;
                struct fixture f;
                init(&f, HOST_AESNI, 262224, 29);
                CHECK(tx_read(&f.tx,f.key) == DISCARD);
                discarded(&f.tx);
                CHECK(sends == target && receives == target - (trial != INTERRUPT_RECV));
                CHECK(f.tx.stats.sends == sends && f.tx.stats.receives == receives);
                CHECK(trial != REDUCED || (result >= 0 && (size_t)result < requested));
                printf("%s,%zu,%s,%zu,%zu,%zu,%zu,%d,%zd,discard\n",
                       names[lab.layout],batch,tests[trial],target,sends,receives,
                       requested,capacity,result);
                drop(&f);
            }
        }
    return 0;
}
