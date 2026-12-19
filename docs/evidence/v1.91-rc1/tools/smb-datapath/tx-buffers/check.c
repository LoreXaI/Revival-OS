/* SPDX-License-Identifier: GPL-3.0-or-later */
#define UNIT_TEST
#include "tx.c"
#include <assert.h>
#include <pthread.h>
#include <sys/wait.h>

static void exercise(size_t n, size_t batch, uint32_t serial)
{
    uint8_t bytes[16] = {0x42, 0x11}, aad[32] = {0}, tag[16];
    memcpy(aad, &serial, sizeof(serial));
    gnutls_datum_t key = {.data = bytes, .size = 16};
    gnutls_aead_cipher_hd_t h;
    size_t clen = n+16;
    uint8_t *plain = malloc(n+1), *ref = malloc(clen);
    uint8_t *raw = malloc(n+2), *p = raw+1;
    struct metrics m = {0};
    struct iovec v[20] = {{0}};
    size_t parts[] = {1, 0, 6, 8, 1, 3, 43, 7, 11, 4009, 9, 0, batch-4101, 5};
    size_t j = 0, off = 0;
    assert(plain && ref && raw);
    raw[0] = p[n] = 0x5a;
    assert(!gnutls_aead_cipher_init(&h, GNUTLS_CIPHER_AES_128_CCM, &key));
    for (size_t i = 0; i < n; ++i)
        plain[i] = (uint8_t)(i*19+serial);
    memcpy(p, plain, n);
    for (; j < sizeof(parts)/sizeof(*parts); ++j) {
        size_t len = parts[j] < n-off ? parts[j] : n-off;
        v[j] = (struct iovec){len ? p+off : NULL, len};
        off += len;
    }
    v[j++] = (struct iovec){p+off, n-off};
    assert(!gnutls_aead_cipher_encrypt(h, aad, 11, aad, 32, 16, plain, n, ref, &clen));
    assert(!stream(bytes, aad, aad, v, j, n, batch, tag, &m));
    assert(clen == n+16 && !memcmp(ref, p, n) && !memcmp(ref+n, tag, 16));
    assert(m.batches == (n+batch-1)/batch && m.copies <= 32*j);
    assert(!gnutls_aead_cipher_decryptv2(h, aad, 11, &(struct iovec){aad,32}, 1,
                                        v, j, tag, 16));
    assert(!memcmp(p, plain, n) && raw[0] == 0x5a && p[n] == 0x5a);
    gnutls_aead_cipher_deinit(h);
    free(raw);
    free(ref);
    free(plain);
}

static void *session(void *arg)
{
    uint32_t id = (uintptr_t)arg;
    for (int i = 0; i < 10; ++i)
        exercise(131073+i, 32768, id*1000+i);
    return NULL;
}

static int passthrough;
static int untouched(gnutls_aead_cipher_hd_t h, const void *n, size_t nl,
                     const giovec_t *a, int ac, const giovec_t *v, int vc,
                     void *tag, size_t *tl)
{
    assert(h && n && nl && a && ac && v && vc && tag && tl);
    ++passthrough;
    return GNUTLS_E_INVALID_REQUEST;
}

static void faults(void)
{
    uint8_t bytes[16] = {0x42}, tf[52] = "\xfdSMB", head[64] = "\xfeSMB";
    uint8_t body[16] = {17,0,80,0,0,0,2}, data[131072] = {0};
    uint8_t tag[16] = {0}, zero[16] = {0};
    size_t tl = 16;
    tf[36] = 80;
    tf[38] = 2;
    head[4] = 64;
    head[12] = 8;
    head[16] = 1;
    struct smb2_signing_key k = {.blob = {bytes, sizeof(bytes)}, .cipher_algo_id = 1};
    gnutls_datum_t key = {.data = bytes, .size = 16};
    assert(!gnutls_aead_cipher_init(&k.cipher_hnd, GNUTLS_CIPHER_AES_128_CCM, &key));
    struct iovec v[] = {{tf, 52}, {head, 64}, {body, 16}, {data, sizeof(data)}};
    struct iovec a = {tf+20, 32};
    struct scope here = {&k, v, 4};
    active = &here;
    gnutls_tx = untouched;
    limit = 65536;
    struct metrics m = {0};
    assert(stream(bytes, tf+20, tf+20, v+1, 3, 131151, limit, tag, &m) < 0);
    assert(!m.calls && !m.batches && head[0] == 0xfe);
    for (int i = 0; i < 5; ++i) {
        head[12] = i == 0 ? 9 : 8;
        body[2] = i == 1 ? 88 : 80;
        k.cipher_algo_id = i == 2 ? 2 : 1;
        here.count = i == 3 ? 5 : 4;
        v[3].iov_base = i == 4 ? (void *)head : (void *)data;
        assert(gnutls_aead_cipher_encryptv2(k.cipher_hnd, tf+20, 11, &a, 1, v+1, 3,
                                           tag, &tl) == GNUTLS_E_INVALID_REQUEST);
        assert(passthrough == i+1 && head[0] == 0xfe && !memcmp(tag, zero, 16));
    }
    v[3].iov_base = data;
    for (fail_batch = 1; fail_batch <= 3; ++fail_batch) {
        uint8_t hcopy[64], bcopy[16];
        memcpy(hcopy, head, 64);
        memcpy(bcopy, body, 16);
        tf[20] = fail_batch;
        assert(gnutls_aead_cipher_encryptv2(k.cipher_hnd, tf+20, 11, &a, 1, v+1, 3,
                                           tag, &tl) == GNUTLS_E_ENCRYPTION_FAILED);
        assert(passthrough == 5 && !memcmp(tag, zero, 16));
        assert((!memcmp(hcopy, head, 64)) == (fail_batch == 1));
        /* Discard the failed response and restore a fresh synthetic fixture. */
        memcpy(head, hcopy, 64);
        memcpy(body, bcopy, 16);
        memset(data, 0, sizeof(data));
    }
    fail_batch = 0;
    tf[20] = 4;
    assert(!gnutls_aead_cipher_encryptv2(k.cipher_hnd, tf+20, 11, &a, 1, v+1, 3,
                                         tag, &tl));
    assert(passthrough == 5 && !memcmp(tf, "\xfdSMB", 4));
    active = NULL;
    gnutls_aead_cipher_deinit(k.cipher_hnd);
}

int main(void)
{
    assert(!gnutls_global_init());
    uint32_t serial = 0;
    size_t edges[] = {1,16,32768,65536,98304,131072,8388608};
    for (size_t b = 32768; b <= 131072; b += 32768) {
        for (size_t i = 0; i < sizeof(edges)/sizeof(*edges); ++i)
            for (size_t n = edges[i]-1; n <= edges[i]+1; ++n)
                exercise(n, b, ++serial);
        exercise(8388688, b, ++serial);
    }
    faults();
    pthread_t workers[2];
    for (uintptr_t i = 0; i < 2; ++i)
        assert(!pthread_create(&workers[i], NULL, session, (void *)(i+2)));
    for (int i = 0; i < 2; ++i)
        assert(!pthread_join(workers[i], NULL));
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        assert(active == NULL);
        exercise(131075, 98304, 4000);
        _exit(0);
    }
    int status;
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && !WEXITSTATUS(status));
    gnutls_global_deinit();
    printf("%u split vectors, unsupported shapes, 3 faults, threads and fork OK\n", serial);
}
