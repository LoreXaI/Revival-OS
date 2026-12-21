/* Host wrappers: observe only syscall shape and counts, never record contents. */
#define main original_suite
#include "test.c"
#undef main
#include <dirent.h>
#include <errno.h>

struct ledger {
    unsigned open, accepted, closed, cbc, ecb, sends, recvs, inject;
    int child, cbc_parent, ecb_parent;
    bool unsatisfied, faulted;
};
static struct ledger k;
static int reuse;

static unsigned descriptors(void)
{
    DIR *d = opendir("/proc/self/fd");
    CHECK(d);
    unsigned n = 0;
    while (readdir(d))
        ++n;
    CHECK(!closedir(d));
    return n;
}

int __real_accept4(int, struct sockaddr *, socklen_t *, int);
int __real_close(int);
ssize_t __real_sendmsg(int, const struct msghdr *, int);
ssize_t __real_recv(int, void *, size_t, int);

int __wrap_accept4(int parent, struct sockaddr *a, socklen_t *n, int flags)
{
    CHECK(!k.open && !k.unsatisfied && flags == SOCK_CLOEXEC);
    int fd = __real_accept4(parent, a, n, flags);
    CHECK(fd >= 0);
    ++k.open;
    ++k.accepted;
    if (!k.cbc)
        k.cbc_parent = parent;
    if (parent != k.cbc_parent) {
        if (!k.ecb)
            k.ecb_parent = parent;
        CHECK(parent == k.ecb_parent);
    } else {
        CHECK(!k.ecb);
    }
    k.child = fd;
    return fd;
}

ssize_t __wrap_sendmsg(int fd, const struct msghdr *msg, int flags)
{
    CHECK(k.open == 1 && fd == k.child && !k.unsatisfied);
    CHECK(flags == (MSG_DONTWAIT | MSG_NOSIGNAL));
    unsigned ops = 0, iv = 0;
    struct msghdr m = *msg;
    for (struct cmsghdr *c = CMSG_FIRSTHDR(&m); c; c = CMSG_NXTHDR(&m, c)) {
        CHECK(c->cmsg_level == SOL_ALG);
        if (c->cmsg_type == ALG_SET_OP) {
            CHECK(c->cmsg_len == CMSG_LEN(sizeof(uint32_t)));
            ++ops;
        } else {
            CHECK(c->cmsg_type == ALG_SET_IV);
            CHECK(c->cmsg_len == CMSG_LEN(sizeof(struct af_alg_iv) + BLOCK));
            ++iv;
        }
    }
    CHECK(ops == 1 && iv <= 1);
    if (iv) {
        CHECK(k.ecb_parent == -1 && !k.ecb);
        ++k.cbc;
    } else {
        CHECK(k.ecb_parent != -1 && k.cbc && k.cbc_parent != k.ecb_parent);
        ++k.ecb;
    }
    ++k.sends;
    k.unsatisfied = true;
    return __real_sendmsg(fd, msg, flags);
}

ssize_t __wrap_recv(int fd, void *b, size_t n, int flags)
{
    CHECK(fd == k.child && flags == MSG_WAITALL && k.unsatisfied);
    ++k.recvs;
    ssize_t got = __real_recv(fd, b, n, flags);
    CHECK(got == (ssize_t)n);
    k.unsatisfied = false;
    return got;
}

int __wrap_close(int fd)
{
    int result = __real_close(fd);
    CHECK(!result);
    if (fd == k.child) {
        CHECK(k.open == 1 && !k.unsatisfied);
        --k.open;
        ++k.closed;
        k.child = -1;
        if (k.inject == k.closed) {
            k.faulted = true;
            errno = EIO;
            return -1;
        }
    }
    return result;
}

static struct ledger one(size_t n, unsigned id, unsigned inject)
{
    unsigned prior = descriptors();
    struct fixture f;
    init(&f, HOST_AESNI, n, id);
    struct tx *t = &f.tx;
    struct faults faults = {0};
    t->test = &faults;
    k = (struct ledger){.inject = inject, .child = -1, .ecb_parent = -1, .cbc_parent = -1};
    enum outcome result = tx_read(t, f.key);
    if (inject) {
        CHECK(result == DISCARD && k.faulted && k.closed == inject);
        CHECK((k.ecb > 0) == (inject == 2));
        discarded(t);
    } else {
        CHECK(result == SEALED);
        oracle(&f, false);
        CHECK(t->stats.cbc == k.cbc && t->stats.ecb == k.ecb);
        CHECK(k.accepted == (reuse ? 2 : k.cbc + k.ecb));
    }
    CHECK(!k.open && !k.unsatisfied && k.closed == k.accepted);
    CHECK(t->stats.accepts == k.accepted && t->stats.closes == k.closed + 2);
    CHECK(t->stats.sends == k.sends && t->stats.receives == k.recvs && k.sends == k.recvs);
    CHECK(t->stats.wipe == BATCH + 32 && descriptors() == prior);
    drop(&f);
    return k;
}

int main(int argc, char **argv)
{
    CHECK(argc == 2);
    reuse = atoi(argv[1]);
    batch = BATCH;
    unsigned baseline = descriptors();
    if (reuse) {
        one(245697, 140, 1);
        one(245697, 141, 2);
    }
    unsigned a = 0, c = 0, s = 0, q = 0;
    for (unsigned i = 0; i < 7; ++i) {
        struct ledger r = one(i == 6 ? 1048656 : LIMIT, i+142, 0);
        a += r.accepted;
        c += r.closed + 2;
        s += r.sends;
        q += r.cbc;
    }
    CHECK(descriptors() == baseline && s == 846 && q == 423);
    CHECK(a == (reuse ? 14 : 846) && c == a + 14);
    printf("accept=%u close=%u send=%u recv=%u explicit_iv=%u fd_delta=0 child_close_faults=%u\n",
           a, c, s, s, q, reuse ? 2 : 0);
    return 0;
}
