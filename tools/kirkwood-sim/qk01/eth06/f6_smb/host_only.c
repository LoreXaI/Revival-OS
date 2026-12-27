// SPDX-License-Identifier: GPL-3.0-or-later
/* Linked into the test twin ONLY. No host provider in the P4 artifacts. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <linux/if_alg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#ifndef F6_TEST_ONLY
#error "Only in the local ABI check"
#endif

int __real_bind(int, const struct sockaddr *, socklen_t);
int __real_accept4(int, struct sockaddr *, socklen_t *, int);
ssize_t __real_sendmsg(int, const struct msghdr *, int);
ssize_t __real_recv(int, void *, size_t, int);
static int mac, cbc_fd, ecb_fd;
static unsigned sent;

static int test(const char *name)
{
    const char *trial = getenv("F6_FAILURE");
    return trial && !strcmp(trial, name);
}

int __wrap_bind(int fd, const struct sockaddr *addr, socklen_t len)
{
    struct sockaddr_alg a;
    assert(len == sizeof(a));
    memcpy(&a, addr, len);
    assert(a.salg_family == AF_ALG && !strcmp((char *)a.salg_type, "skcipher"));
    if (!strcmp((char *)a.salg_name, "mv-cbc-aes")) {
        cbc_fd = fd;
        strcpy((char *)a.salg_name, "cbc-aes-aesni");
    } else {
        ecb_fd = fd;
        assert(!strcmp((char *)a.salg_name, "mv-ecb-aes"));
        strcpy((char *)a.salg_name, "ecb-aes-aesni");
    }
    return __real_bind(fd, (const struct sockaddr *)&a, len);
}

int __wrap_accept4(int fd, struct sockaddr *sa, socklen_t *len, int flags)
{
    assert(flags == SOCK_CLOEXEC);
    assert(cbc_fd != ecb_fd && (fd == cbc_fd || fd == ecb_fd));
    mac = fd == cbc_fd;
    if (test(mac ? "decline" : "accept_ecb")) {
        errno = EMFILE;
        return -1;
    }
    int child = __real_accept4(fd, sa, len, flags);
    assert(child >= 0);
    /* Simulate the published H3 defaults on the child only, before IO. */
    int snd, rcv, half = 90112;
    assert(!setsockopt(child, SOL_SOCKET, SO_SNDBUF, &half, sizeof(half)));
    assert(!setsockopt(child, SOL_SOCKET, SO_RCVBUF, &half, sizeof(half)));
    socklen_t n = sizeof(int);
    assert(!getsockopt(child, SOL_SOCKET, SO_SNDBUF, &snd, &n));
    assert(!getsockopt(child, SOL_SOCKET, SO_RCVBUF, &rcv, &n));
    fprintf(stderr, "child,%d,%d,%d\n", mac, snd, rcv);
    sent = 0;
    return child;
}

ssize_t __wrap_sendmsg(int fd, const struct msghdr *msg, int flags)
{
    size_t n = 0;
    assert(flags == (MSG_DONTWAIT | MSG_NOSIGNAL));
    for (size_t j=0; j<msg->msg_iovlen; ++j)
        n += msg->msg_iov[j].iov_len;
    if (msg->msg_iovlen != 1) {
        assert(mac && !sent && msg->msg_iovlen == 4);
        assert(msg->msg_iov[0].iov_len == 64 && msg->msg_iov[1].iov_len == 64);
        assert(msg->msg_iov[2].iov_len == 16 && msg->msg_iov[3].iov_len == n-144);
    }
    fprintf(stderr, "op,%d,%zu,%zu\n", mac, msg->msg_iovlen, n);
    ++sent;
    if (mac && test("send_eintr")) {
        errno = EINTR;
        return -1;
    }
    if (mac && test("sndbuf")) {
        int wanted = 4096;
        assert(!setsockopt(fd, SOL_SOCKET, SO_SNDBUF, &wanted, sizeof(wanted)));
        ssize_t got = __real_sendmsg(fd, msg, flags);
        assert(got > 0 && (size_t)got < n);
        fprintf(stderr, "short,%zd\n", got);
        return got;
    }
    return __real_sendmsg(fd, msg, flags);
}

ssize_t __wrap_recv(int fd, void *b, size_t n, int flags)
{
    assert(flags == MSG_WAITALL);
    if (!mac && sent == 2 && test("recv_eintr")) {
        errno = EINTR;
        return -1;
    }
    return __real_recv(fd, b, n, flags);
}
