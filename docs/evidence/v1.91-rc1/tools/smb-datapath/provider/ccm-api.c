/* Lab only. Known answers and whole-message interop with the existing RX API.
 * The two full outputs and RX scratch belong to the comparison harness. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <gnutls/crypto.h>
#include <nettle/ccm.h>
#include <nettle/version.h>

#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "CCM check failed at line %d\n", __LINE__); \
    exit(EXIT_FAILURE); } } while (0)

static size_t tx(const uint8_t *key, const uint8_t *nonce, size_t nn,
                 const uint8_t *aad, size_t na, size_t nt,
                 const uint8_t *in, size_t n, size_t batch, uint8_t *out)
{
    struct ccm_aes128_ctx ctx;
    size_t calls = 0;
    CHECK(batch && batch % CCM_BLOCK_SIZE == 0);
    ccm_aes128_set_key(&ctx, key);
    ccm_aes128_set_nonce(&ctx, nn, nonce, na, n, nt);
    ccm_aes128_update(&ctx, na, aad);
    for (size_t pos = 0; pos < n; ) {
        size_t step = n - pos < batch ? n - pos : batch;
        ccm_aes128_encrypt(&ctx, step, out + pos, in + pos);
        pos += step;
        calls++;
    }
    ccm_aes128_digest(&ctx, nt, out + n);
    gnutls_memset(&ctx, 0, sizeof(ctx));
    return calls;
}

/* RFC 3610 section 8, packet vectors 1 and 2, clear header excluded from answer. */
static void known_answers(void)
{
    static const uint8_t expected[2][32] = {
        {0x58,0x8c,0x97,0x9a,0x61,0xc6,0x63,0xd2,0xf0,0x66,0xd0,0xc2,0xc0,0xf9,0x89,0x80,
         0x6d,0x5f,0x6b,0x61,0xda,0xc3,0x84,0x17,0xe8,0xd1,0x2c,0xfd,0xf9,0x26,0xe0},
        {0x72,0xc9,0x1a,0x36,0xe1,0x35,0xf8,0xcf,0x29,0x1c,0xa8,0x94,0x08,0x5c,0x87,0xe3,
         0xcc,0x15,0xc4,0x39,0xc9,0xe4,0x3a,0x3b,0xa0,0x91,0xd5,0x6e,0x10,0x40,0x09,0x16}
    };
    uint8_t key[16], packet[32], out[32];
    for (size_t i = 0; i < sizeof(key); i++) key[i] = 0xc0 + i;
    for (size_t i = 0; i < sizeof(packet); i++) packet[i] = i;
    for (size_t i = 0; i < 2; i++) {
        const uint8_t nonce[] = {0,0,0,3+i,2+i,1+i,i,0xa0,0xa1,0xa2,0xa3,0xa4,0xa5};
        CHECK(tx(key, nonce, sizeof(nonce), packet, 8, 8, packet + 8,
                 23 + i, 16, out) == 2);
        CHECK(!memcmp(out, expected[i], 31 + i));
    }
}

int main(void)
{
    enum { K = 1024, M = K * K, N = 8 * M + 80, TAG = 16 };
    const size_t lengths[] = {0,1,15,16,17,64*K-1,64*K,64*K+1,96*K-1,96*K,96*K+1,
                              128*K-1,128*K,128*K+1,8*M-1,8*M,8*M+1,N};
    const size_t batches[] = {96*K,128*K,64*K,32*K};
    uint8_t key[16] = {1}, nonce[11] = {2}, aad[32] = {3};
    uint8_t *source = malloc(N + 1), *output = malloc(N + TAG + 3);
    uint8_t *reference = malloc(N + TAG), *opened = malloc(N);
    CHECK(source && output && reference && opened);
    uint8_t *in = source + 1, *out = output + 3;
    for (size_t i = 0; i < N; i++) in[i] = (uint8_t)(i ^ (i >> 11));
    CHECK(!getenv("REVIVAL_CCM_LAB"));
    CHECK(!gnutls_global_init());
    known_answers();
    gnutls_aead_cipher_hd_t aead;
    const gnutls_datum_t k = {key, sizeof(key)};
    CHECK(!gnutls_aead_cipher_init(&aead, GNUTLS_CIPHER_AES_128_CCM, &k));
    unsigned int cases = 0, rejected = 0;
    size_t calls[sizeof(batches) / sizeof(*batches)] = {0};
    for (size_t i = 0; i < sizeof(lengths) / sizeof(*lengths); i++) {
        const size_t n = lengths[i];
        nonce[1] = i;
        size_t written = n + TAG;
        CHECK(!gnutls_aead_cipher_encrypt(aead, nonce, sizeof(nonce), aad, sizeof(aad),
                                          TAG, in, n, reference, &written));
        CHECK(written == n + TAG);
        for (size_t j = 0; j < sizeof(batches) / sizeof(*batches); j++) {
            size_t count = tx(key, nonce, sizeof(nonce), aad, sizeof(aad), TAG,
                              in, n, batches[j], out);
            CHECK(count == (n + batches[j] - 1) / batches[j]);
            CHECK(!memcmp(out, reference, written));
            if (n == N) calls[j] = count;
            cases++;
        }
        size_t size = N;
        CHECK(!gnutls_aead_cipher_decrypt(aead, nonce, sizeof(nonce), aad, sizeof(aad),
                                          TAG, out, written, opened, &size));
        CHECK(size == n && !memcmp(opened, in, n));
        for (size_t j = 0; j < (n ? 3u : 2u); j++) {
            uint8_t *byte = j == 0 ? out + n : (j == 1 ? aad : out + n/2);
            *byte ^= 1;
            size = N;
            CHECK(gnutls_aead_cipher_decrypt(aead, nonce, sizeof(nonce), aad, sizeof(aad),
                                             TAG, out, written, opened, &size)
                  == GNUTLS_E_DECRYPTION_FAILED);
            gnutls_memset(opened, 0, n);
            *byte ^= 1;
            rejected++;
        }
    }
    printf("{\"gnutls\":\"%s\",\"nettle_major_minor\":\"%d.%d\","
           "\"rfc3610\":[1,2],\"tx_matches\":%u,\"rx_ok\":%zu,\"rx_rejected\":%u,"
           "\"full_bytes\":%d,\"batch_KiB\":[96,128,64,32],\"full_calls\":[%zu,%zu,%zu,%zu],"
           "\"ctx_bytes\":%zu,\"hardware\":false}\n",
           gnutls_check_version(NULL), nettle_version_major(), nettle_version_minor(),
           cases, sizeof(lengths) / sizeof(*lengths), rejected, N,
           calls[0], calls[1], calls[2], calls[3], sizeof(struct ccm_aes128_ctx));
    gnutls_aead_cipher_deinit(aead);
    gnutls_global_deinit();
    free(opened);
    free(reference);
    free(output);
    free(source);
    return 0;
}
