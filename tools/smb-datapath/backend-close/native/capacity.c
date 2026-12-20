/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Standalone host-only transport check, not an adapter or READ. Observe
 * default socket budgets on the actual operation fd. Never change them. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <errno.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "capacity check at %d\n", __LINE__); exit(1); } } while (0)
static int sndbuf, rcvbuf, error;
static ssize_t sent, received;

static int budget(int fd, int option)
{
    socklen_t len = sizeof(int);
    int n = 0;
    CHECK(!getsockopt(fd, SOL_SOCKET, option, &n, &len) && len == sizeof(int) && n > 0);
    return n;
}

static ssize_t observe_send(int fd, const struct msghdr *msg, int flags)
{
    sndbuf = budget(fd, SO_SNDBUF);
    rcvbuf = budget(fd, SO_RCVBUF);
    sent = sendmsg(fd, msg, flags);
    if (sent < 0)
        error = errno;
    return sent;
}

static ssize_t observe_receive(int fd, void *b, size_t n, int flags)
{
    received = recv(fd, b, n, flags);
    if (received < 0)
        error = errno;
    return received;
}

#define sendmsg observe_send
#define recv observe_receive
#include "tx.c"
#undef sendmsg
#undef recv

static void sample(struct tx *t, const struct aes128_ctx *ctx, int fd, bool cbc, size_t n)
{
    uint8_t iv[BLOCK] = {0};
    uint8_t *blocks = calloc(1, n), *expected = calloc(1, n);
    CHECK(blocks && expected);
    sent = received = -1;
    error = sndbuf = rcvbuf = 0;
    bool ok = afalg(t, fd, blocks, n, cbc ? iv : NULL, n, n);
    CHECK(sndbuf && rcvbuf);
    if (ok) {
        if (cbc)
            cbc_aes128_encrypt(ctx, iv, n, expected, expected);
        else
            aes128_encrypt(ctx, n, expected, expected);
        CHECK(!memcmp(blocks, expected, n));
    }
    printf("%s,%d,%d,%zu,%zd,%zd,%d,%s\n", cbc ? "cbc-aes-aesni" : "ecb-aes-aesni",
           sndbuf, rcvbuf, n, sent, received, error, ok ? "verified" : "discard");
    free(blocks);
    free(expected);
}

int main(void)
{
    struct tx t = {.provider = HOST_AESNI};
    const uint8_t key[BLOCK] = {0x69};
    struct aes128_ctx ctx;
    aes128_set_encrypt_key(&ctx, key);
    struct cipher_pair pair = {.ecb = -1, .cbc = -1};
    CHECK(start(&t, &pair, key));
    long page = sysconf(_SC_PAGESIZE);
    CHECK(page >= 4096);
    puts("driver,sndbuf_B,rcvbuf_B,request_B,send_B,recv_B,errno,comparison");
    for (int cbc = 0; cbc < 2; ++cbc) {
        int fd = cbc ? pair.cbc : pair.ecb;
        const size_t requested[] = {32768, 65536, 98304, 122880, 122976, 123024,
                                    131072, 131088, 131136};
        for (size_t i = 0; i < sizeof(requested) / sizeof(*requested); i++)
            sample(&t, &ctx, fd, cbc, requested[i]);
        /* Check the page-aligned prediction on the host. A larger budget
         * stays unclassified beyond the bounded diagnostic window. */
        size_t cap = (sndbuf / page ? sndbuf / page : 1) * page;
        if (cap <= 8 * 1024 * 1024) {
            sample(&t, &ctx, fd, cbc, cap - BLOCK);
            sample(&t, &ctx, fd, cbc, cap);
            sample(&t, &ctx, fd, cbc, cap + BLOCK);
        }
    }
    CHECK(finish(&t, &pair));
    explicit_bzero(&ctx, sizeof(ctx));
    return 0;
}
