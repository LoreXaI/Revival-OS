/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Offline only. Observe the public Nettle callback, without replacing AES.
 * Only counts leave the process. Comparator storage is not provider scratch. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <gnutls/crypto.h>
#include <nettle/ccm.h>
#include <nettle/version.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "check failed at %d\n", __LINE__); \
                                  exit(EXIT_FAILURE); } } while (0)
struct counts {
    size_t single, multi, largest, bytes, aliases;
};

struct probe {
    struct aes128_ctx key;
    struct counts *counts;
};

static void observe(const void *p, size_t n, uint8_t *dst, const uint8_t *src)
{
    const struct probe *state = p;
    struct counts *c = state->counts;
    CHECK(n && n % AES_BLOCK_SIZE == 0);
    if (n == AES_BLOCK_SIZE)
        c->single++;
    else
        c->multi++;
    if (n > c->largest)
        c->largest = n;
    c->bytes += n;
    c->aliases += dst == src;
    aes128_encrypt(&state->key, n, dst, src);
}

static void trial(const uint8_t *key, const uint8_t *nonce, size_t nn,
                  const uint8_t *aad, size_t na, uint8_t *buf, size_t n,
                  size_t tag, const uint8_t *reference, size_t batch, int split)
{
    struct ccm_ctx ctx;
    struct counts c = {0};
    struct probe state = {.counts = &c};
    size_t calls = 0;
    aes128_set_encrypt_key(&state.key, key);
    ccm_set_nonce(&ctx, &state, observe, nn, nonce, na, n, tag);
    ccm_update(&ctx, &state, observe, na, aad);
    for (size_t pos = 0; pos < n; ) {
        /* Same call boundaries as 64 + 16 + D in the private TX cursor.
         * Contiguous storage here. No Samba or socket path. */
        size_t step = batch - pos % batch;
        if (split && pos < 80)
            step = pos < 64 ? 64 : 16;
        if (step > n - pos)
            step = n - pos;
        ccm_encrypt(&ctx, &state, observe, step, buf + pos, buf + pos);
        calls++;
        pos += step;
    }
    ccm_digest(&ctx, &state, observe, tag, buf + n);
    gnutls_memset(&state, 0, sizeof(state));
    gnutls_memset(&ctx, 0, sizeof(ctx));
    CHECK(!memcmp(buf, reference, n + tag));
    printf("%zu,%zu,%d,%zu,%zu,%zu,%zu,%zu,%zu\n", n, batch, split,
           calls, c.single, c.multi, c.largest, c.bytes, c.aliases);
}

static void public_vector(void)
{
    /* RFC 3610 section 8, packet vector 1, excluding the clear header. */
    const uint8_t expected[] = {
        0x58,0x8c,0x97,0x9a,0x61,0xc6,0x63,0xd2,0xf0,0x66,0xd0,0xc2,0xc0,0xf9,0x89,0x80,
        0x6d,0x5f,0x6b,0x61,0xda,0xc3,0x84,0x17,0xe8,0xd1,0x2c,0xfd,0xf9,0x26,0xe0
    };
    const uint8_t nonce[] = {0,0,0,3,2,1,0,0xa0,0xa1,0xa2,0xa3,0xa4,0xa5};
    uint8_t key[16], packet[8 + 23 + 8] = {0};
    for (size_t i = 0; i < sizeof(key); i++) key[i] = 0xc0 + i;
    for (size_t i = 0; i < 31; i++) packet[i] = i;
    trial(key, nonce, sizeof(nonce), packet, 8, packet + 8, 23, 8, expected, 16, 0);
    gnutls_memset(key, 0, sizeof(key));
}

int main(void)
{
    enum { N = 8388688, TAG = 16 };
    const size_t lengths[] = {122960, 131152, N, N, N};
    const size_t batches[] = {32768, 32768, 32768, 131072, N};
    uint8_t key[16] = {1}, nonce[11] = {2}, aad[32] = {3};
    uint8_t *buf = malloc(N + TAG), *ref = malloc(N + TAG);
    CHECK(buf && ref && !getenv("REVIVAL_CCM_LAB"));
    CHECK(!gnutls_global_init());
    CHECK(nettle_version_major() == 3 && nettle_version_minor() == 10);
#ifdef __arm__
    CHECK(!strcmp(gnutls_check_version(NULL), "3.8.13"));
#endif
    puts("message_B,batch_B,split_header,encrypt_calls,one_block,multi_block,max_B,aes_B,in_place");
    public_vector();
    gnutls_aead_cipher_hd_t aead;
    const gnutls_datum_t k = {key, sizeof(key)};
    CHECK(!gnutls_aead_cipher_init(&aead, GNUTLS_CIPHER_AES_128_CCM, &k));
    for (size_t i = 0; i < sizeof(lengths) / sizeof(*lengths); i++) {
        const size_t n = lengths[i];
        size_t written = n + TAG;
        nonce[1] = i;
        for (size_t j = 0; j < n; j++) buf[j] = (uint8_t)(j ^ (j >> 13));
        CHECK(!gnutls_aead_cipher_encrypt(aead, nonce, sizeof(nonce), aad, sizeof(aad),
                                          TAG, buf, n, ref, &written));
        CHECK(written == n + TAG);
        trial(key, nonce, sizeof(nonce), aad, sizeof(aad), buf, n, TAG, ref, batches[i], i != 4);
    }
    gnutls_aead_cipher_deinit(aead);
    gnutls_memset(key, 0, sizeof(key));
    gnutls_memset(buf, 0, N + TAG);
    gnutls_memset(ref, 0, N + TAG);
    free(buf);
    free(ref);
    gnutls_global_deinit();
    return 0;
}
