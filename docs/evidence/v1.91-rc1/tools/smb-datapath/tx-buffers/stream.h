/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef TX_STREAM_H
#define TX_STREAM_H
#include <string.h>
#include <nettle/ccm.h>
#include "lab.h"

struct metrics {
    size_t copies, allocations, peak, batches, calls;
};

struct cursor {
    const struct iovec *v;
    size_t offset;
};

/* Called only with positive remaining length and a prevalidated vector sum. */
static size_t available(struct cursor *c)
{
    while (c->offset == c->v->iov_len) {
        ++c->v;
        c->offset = 0;
    }
    return c->v->iov_len - c->offset;
}

/* Return the cursor immediately after a cross-vector fragment. */
static struct cursor fragment(struct cursor c, uint8_t *p, size_t n, int put)
{
    while (n) {
        size_t len = available(&c);
        uint8_t *q = (uint8_t *)c.v->iov_base + c.offset;
        if (len > n)
            len = n;
        if (put)
            memcpy(q, p, len);
        else
            memcpy(p, q, len);
        c.offset += len;
        p += len;
        n -= len;
    }
    return c;
}

#ifdef UNIT_TEST
static _Thread_local size_t fail_batch;
#endif

/* Nettle requires a complete block on every non-final update. The only
 * gathered bytes belong to a block split between separate iovecs. */
static int stream(const uint8_t key[16], const uint8_t nonce[11],
                  const uint8_t aad[32], const struct iovec *v, size_t count,
                  size_t total, size_t limit, uint8_t tag[16], struct metrics *m)
{
    struct ccm_aes128_ctx ctx;
    uint8_t block[CCM_BLOCK_SIZE];
    struct cursor c = {v, 0};
    size_t sum = 0, left = total;
    int rc = GNUTLS_E_ENCRYPTION_FAILED;

    if (!limit || limit % sizeof(block) || total > 8388608 + 80)
        return GNUTLS_E_INVALID_REQUEST;
    for (size_t i = 0; i < count; ++i) {
        if ((v[i].iov_len && !v[i].iov_base) || v[i].iov_len > total - sum)
            return GNUTLS_E_INVALID_REQUEST;
        sum += v[i].iov_len;
    }
    if (sum != total)
        return GNUTLS_E_INVALID_REQUEST;

    m->peak = sizeof(ctx) + sizeof(block);
    ccm_aes128_set_key(&ctx, key);
    ccm_aes128_set_nonce(&ctx, 11, nonce, 32, total, 16);
    ccm_aes128_update(&ctx, 32, aad);
    while (left) {
        size_t room = left < limit ? left : limit;
        ++m->batches;
#ifdef UNIT_TEST
        if (m->batches == fail_batch)
            goto done;
#endif
        while (room) {
            size_t n = available(&c);
            if (n > room)
                n = room;
            if (n < left)
                n -= n % sizeof(block);
            if (n) {
                uint8_t *p = (uint8_t *)c.v->iov_base + c.offset;
                ccm_aes128_encrypt(&ctx, n, p, p);
                c.offset += n;
            } else {
                n = room < sizeof(block) ? room : sizeof(block);
                fragment(c, block, n, 0);
                ccm_aes128_encrypt(&ctx, n, block, block);
                c = fragment(c, block, n, 1);
                m->copies += 2 * n;
            }
            ++m->calls;
            room -= n;
            left -= n;
        }
    }
    ccm_aes128_digest(&ctx, 16, tag);
    rc = 0;
#ifdef UNIT_TEST
done:
#endif
    explicit_bzero(&ctx, sizeof(ctx));
    explicit_bzero(block, sizeof(block));
    return rc;
}
#endif
