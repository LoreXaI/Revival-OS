/* Compile the pinned backend's TX helpers against a failing transport.
 * There is no actual socket. Never read or return a transformed byte. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <linux/if_alg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#include <gnutls/gnutls.h>

static size_t observed[2];
static ssize_t record_length(int which, const struct msghdr *msg, int flags)
{
    assert((which == 0 || which == 1) && !observed[which]);
    assert(flags == MSG_DONTWAIT && msg->msg_iovlen == 1);
    observed[which] = msg->msg_iov[0].iov_len;
    errno = EAGAIN;
    return -1;
}

#define accept4(fd, ...) (fd)
#define sendmsg record_length
#define recv(...) (abort(), -1)
#define close(...) ((void)0)
#include "tx-helpers.inc"

int main(void)
{
    const struct cipher_pair pair = {.ecb = 0, .cbc = 1};
    const uint8_t nonce[NONCE] = {0}, aad[AAD] = {0};
    uint8_t tag[BLOCK];
    const size_t lengths[] = {0, 1, 16, 68, 64*1024+80, 96*1024+80, MAX_PAYLOAD-1, MAX_PAYLOAD};
    puts("message_bytes,cbc_requested,ecb_requested");
    for (size_t i = 0; i < sizeof(lengths) / sizeof(*lengths); ++i) {
        size_t n = lengths[i], rounded = (n + 15) / 16 * 16;
        assert(n <= sizeof(private_plain));
        observed[0] = observed[1] = 0;
        assert(ccm_mac(&pair, nonce, aad, private_plain, n, tag) == TRANSPORT_FAILURE);
        assert(ccm_stream(&pair, nonce, n) == TRANSPORT_FAILURE);
        assert(observed[1] == rounded + 64 && observed[0] == rounded + 16);
        printf("%zu,%zu,%zu\n", n, observed[1], observed[0]);
    }
    return 0;
}
