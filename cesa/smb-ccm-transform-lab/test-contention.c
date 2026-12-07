/* The guarded fixture holds one transform before releasing shared scratch. */
#define _GNU_SOURCE
#include <gnutls/crypto.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { LENGTH = 65537, TAG = 16 };
static unsigned char plain[LENGTH], output[LENGTH];
static unsigned char expected[LENGTH + TAG], held_expected[LENGTH + TAG];
static unsigned char sealed[LENGTH + TAG], held_sealed[LENGTH + TAG];
static const unsigned char nonce[11] = {1}, held_nonce[11] = {2}, aad[32] = {3};
static const char trace_path[] = "/run/revival-ccm-lab.trace";

static void check(int condition, const char *test)
{
    if (!condition) {
        fprintf(stderr, "FAIL %s\n", test);
        exit(EXIT_FAILURE);
    }
}

static gnutls_aead_cipher_hd_t context(const char *mode)
{
    unsigned char key[16] = {4};
    gnutls_datum_t datum = {.data = key, .size = sizeof(key)};
    gnutls_aead_cipher_hd_t handle;
    check(mode ? !setenv("REVIVAL_CCM_LAB", mode, 1) : !unsetenv("REVIVAL_CCM_LAB"), "fixture mode");
    check(!gnutls_aead_cipher_init(&handle, GNUTLS_CIPHER_AES_128_CCM, &datum), "CCM init");
    return handle;
}

static void seal(gnutls_aead_cipher_hd_t handle, const unsigned char iv[11], unsigned char *destination)
{
    size_t length = LENGTH + TAG;
    check(!gnutls_aead_cipher_encrypt(handle, iv, 11, aad, sizeof(aad), TAG,
                                      plain, sizeof(plain), destination, &length) &&
          length == LENGTH + TAG, "seal");
}

static void *hold_transform(void *context)
{
    seal(context, held_nonce, held_sealed);
    return NULL;
}

static void check_trace(void)
{
    static const char *const events[] = {
        "encrypt-busy-fallback", "decrypt-busy-fallback", "auth-rejected", "decrypt-busy-fallback", "encrypt",
    };
    FILE *trace = fopen(trace_path, "r");
    check(trace != NULL, "open fixture trace");
    for (size_t i = 0; i < sizeof(events) / sizeof(*events); i++) {
        char line[80], expected_line[80];
        snprintf(expected_line, sizeof(expected_line), "%s %d\n", events[i], LENGTH);
        check(fgets(line, sizeof(line), trace) && !strcmp(line, expected_line), expected_line);
    }
    check(fgetc(trace) == EOF && !ferror(trace), "unexpected transform or retry in trace");
    check(!fclose(trace), "close fixture trace");
}

int main(void)
{
    alarm(15);
    FILE *trace = fopen(trace_path, "r");
    check(trace && fgetc(trace) == EOF && !ferror(trace), "start with an empty private trace");
    check(!fclose(trace) && !setenv("REVIVAL_CCM_TRACE", "1", 1), "enable fixture trace");
    for (size_t i = 0; i < LENGTH; i++)
        plain[i] = i * 13 + (i >> 8);
    gnutls_aead_cipher_hd_t reference = context(NULL);
    gnutls_aead_cipher_hd_t held = context("hold");
    gnutls_aead_cipher_hd_t competing = context("fixture");
    seal(reference, nonce, expected);
    seal(reference, held_nonce, held_expected);

    int ready[2], release[2];
    check(!pipe(ready) && !pipe(release), "fixture pipes");
    check(dup2(ready[1], 56) == 56 && dup2(release[0], 57) == 57, "fixture descriptors");
    pthread_t worker;
    check(!pthread_create(&worker, NULL, hold_transform, held), "hold worker");
    char state;
    check(read(ready[0], &state, 1) == 1 && state == 'H', "wait for scratch owner");

    /* The owning transform remains blocked until all competing calls return. */
    seal(competing, nonce, sealed);
    check(!memcmp(sealed, expected, sizeof(sealed)), "contended encryption matches software");
    memset(output, 0xa5, sizeof(output));
    sealed[LENGTH] ^= 1;
    size_t length = sizeof(output);
    check(gnutls_aead_cipher_decrypt(competing, nonce, sizeof(nonce), aad, sizeof(aad), TAG,
                                      sealed, sizeof(sealed), output, &length) == GNUTLS_E_DECRYPTION_FAILED,
          "contended decryption rejects bad tag");
    for (size_t i = 0; i < sizeof(output); i++)
        check(output[i] == 0xa5, "bad tag left caller output untouched");
    sealed[LENGTH] ^= 1;
    length = sizeof(output);
    check(!gnutls_aead_cipher_decrypt(competing, nonce, sizeof(nonce), aad, sizeof(aad), TAG,
                                       sealed, sizeof(sealed), output, &length) &&
          length == LENGTH && !memcmp(output, plain, length), "contended authenticated decryption");

    check(write(release[1], "G", 1) == 1 && !pthread_join(worker, NULL), "release scratch owner");
    check(!memcmp(held_sealed, held_expected, sizeof(held_sealed)), "scratch owner's result remained intact");
    check_trace();
    close(57);
    close(56);
    close(release[1]);
    close(release[0]);
    close(ready[1]);
    close(ready[0]);
    gnutls_aead_cipher_deinit(competing);
    gnutls_aead_cipher_deinit(held);
    gnutls_aead_cipher_deinit(reference);
    puts("PASS encrypt/decrypt busy fallback traced, bad tag rejected without retry, both outputs verified");
}
