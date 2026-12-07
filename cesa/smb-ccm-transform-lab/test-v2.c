#define _GNU_SOURCE
#include <gnutls/crypto.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned char clear[65537], candidate_data[65537], software_data[65537], cipher[65537];
static void check(int cond, const char *name)
{
    if (!cond) {
        fprintf(stderr, "FAIL %s\n", name);
        exit(1);
    }
}

static void run(const char *mode)
{
    int keys[2] = {7, 23};
    unsigned char key[16] = {7}, nonce[11] = {1}, aad[32] = {1};
    unsigned char candidate_tag[16], software_tag[16];
    gnutls_datum_t datum = {.data = key, .size = sizeof(key)};
    gnutls_aead_cipher_hd_t expected, candidate;
    unsetenv("REVIVAL_CCM_LAB");
    check(gnutls_aead_cipher_init(&expected, GNUTLS_CIPHER_AES_128_CCM, &datum) == 0, "stock init");
    setenv("REVIVAL_CCM_LAB", mode, 1);
    check(gnutls_aead_cipher_init(&candidate, GNUTLS_CIPHER_AES_128_CCM, &datum) == 0, "candidate init");
    giovec_t v[3] = {{candidate_data, 1}, {candidate_data + 1, 16384},
                     {candidate_data + 16385, sizeof(clear) - 16385}};
    giovec_t v_sw[3] = {{software_data, 1}, {software_data + 1, 16384},
                        {software_data + 16385, sizeof(clear) - 16385}};
    giovec_t auth = {aad, sizeof(aad)};
    for (size_t k = 0; k < 2; k++) {
        if (k) {
            key[0] = keys[k];
            unsetenv("REVIVAL_CCM_LAB");
            check(!gnutls_aead_cipher_set_key(expected, &datum), "stock rekey");
            setenv("REVIVAL_CCM_LAB", mode, 1);
            check(!gnutls_aead_cipher_set_key(candidate, &datum), "candidate rekey");
        }
        nonce[0] = k + 1;
        aad[0] = nonce[0];
        aad[16] = 1; aad[18] = 1; aad[22] = 1; aad[24] = 42;
        memcpy(candidate_data, clear, sizeof(clear));
        memcpy(software_data, clear, sizeof(clear));
        size_t tag_size = 16;
        check(!gnutls_aead_cipher_encryptv2(expected, nonce, sizeof(nonce), &auth, 1, v_sw, 3,
                                             software_tag, &tag_size), "software encryptv2");
        tag_size = 16;
        check(!gnutls_aead_cipher_encryptv2(candidate, nonce, sizeof(nonce), &auth, 1, v, 3,
                                             candidate_tag, &tag_size), "candidate encryptv2");
        check(!memcmp(candidate_data, software_data, sizeof(clear)) &&
              !memcmp(candidate_tag, software_tag, 16) && tag_size == 16, "ciphertext and tag equality");
        memcpy(cipher, candidate_data, sizeof(cipher));
        candidate_tag[2] ^= 1;
        check(gnutls_aead_cipher_decryptv2(candidate, nonce, sizeof(nonce), &auth, 1, v, 3,
                                           candidate_tag, 16) == GNUTLS_E_DECRYPTION_FAILED, "tamper rejected");
        check(!memcmp(candidate_data, cipher, sizeof(cipher)), "caller iovecs unchanged on auth failure");
        candidate_tag[2] ^= 1;
        check(!gnutls_aead_cipher_decryptv2(candidate, nonce, sizeof(nonce), &auth, 1, v, 3,
                                             candidate_tag, 16) &&
              !memcmp(candidate_data, clear, sizeof(clear)), "authenticated decryptv2");
    }
    gnutls_aead_cipher_deinit(candidate);
    gnutls_aead_cipher_deinit(expected);
    printf("PASS %s split in-place iovecs, unchanged CCM wire bytes, rekey, tamper rejected\n", mode);
}

int main(void)
{
    for (size_t n = 0; n < sizeof(clear); n++)
        clear[n] = n * 13 + (n >> 8);
    run("fixture");
    run("fault");
}
