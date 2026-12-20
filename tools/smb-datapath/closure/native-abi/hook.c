/* SPDX-License-Identifier: GPL-3.0-or-later */
/* ABI-specific bridge for one disposable listener. Only the two historical
 * entry points are interposed. All other symbols belong to hidden objects. */
#include "scope.inc"
#include "tx.h"

#ifdef OFFLINE_CHECKS
enum outcome fixture_run(struct tx *, const uint8_t *);
#endif

static void record(const char *route, size_t n, int rc, struct stamp enter,
                   const struct counters *s)
{
    struct stamp end = stamp();
    struct stat st;
    char line[512];
    int len = snprintf(line, sizeof(line),
                       "%s,%zu,%zu,%d,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,"
                       "%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                       route, limit, n, rc, s->cbc, s->ecb, s->cbc_bytes, s->ecb_bytes,
                       s->largest, s->gathered, s->xored, s->first_cbc, s->first_ecb,
                       s->last_cbc, s->last_ecb, s->setup, s->accepts, s->sends,
                       s->receives, s->closes, s->wipe, enter.wall, end.wall-enter.wall,
                       end.cpu-enter.cpu);
    if (len <= 0 || (size_t)len >= sizeof(line) || fstat(fd, &st) ||
        st.st_ino != identity.st_ino || st.st_dev != identity.st_dev ||
        write(fd, line, len) != len)
        trace_failed = 1;
}

int gnutls_aead_cipher_encryptv2(gnutls_aead_cipher_hd_t h, const void *nonce,
                                 size_t nl, const giovec_t *auth, int ac,
                                 const giovec_t *v, int vc, void *tag, size_t *tl)
{
    if (!active || !limit)
        return gnutls_tx(h, nonce, nl, auth, ac, v, vc, tag, tl);
    int in = errno;
    const char *route = eligible(h, nonce, nl, auth, ac, v, vc, tag, tl);
    size_t n = 0;
    for (int i = 0; i < vc; ++i)
        n += v[i].iov_len;
    struct stamp enter = stamp();
    struct tx t = {.batch = limit, .length = n, .count = 3, .provider = MARVELL_CESA};
    atomic_init(&t.gate, PENDING);
    int rc = GNUTLS_E_ENCRYPTION_FAILED;
    bool delegate = route != NULL;
    if (!delegate) {
        memcpy(t.v, v, sizeof(t.v));
        memcpy(t.tf, active->vector[0].iov_base, sizeof(t.tf));
#ifdef OFFLINE_CHECKS
        enum outcome answer = fixture_run(&t, active->key->blob.data);
#else
        enum outcome answer = tx_read(&t, active->key->blob.data);
#endif
        if (answer == DECLINE) {
            /* Only allowed before any operation, with all vectors intact. */
            route = "decline";
            delegate = true;
        } else if (answer == SEALED && atomic_load(&t.gate) == PUBLISHED) {
#ifdef OFFLINE_CHECKS
            route = "fixture";
#else
            route = "marvell";
#endif
            memcpy(tag, t.tf + 4, BLOCK);
            rc = 0;
        } else {
            /* tx_read has withdrawn modified buffers. Never retry this PDU. */
            route = "discard";
        }
    }
    errno = in;
    if (delegate)
        rc = gnutls_tx(h, nonce, nl, auth, ac, v, vc, tag, tl);
    int out = errno;
    if (fd >= 0 && !trace_failed)
        record(route, n, rc, enter, &t.stats);
    explicit_bzero(&t, sizeof(t));
    errno = out;
    return rc;
}
