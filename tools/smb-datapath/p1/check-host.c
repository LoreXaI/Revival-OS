/* SPDX-License-Identifier: GPL-3.0-or-later */
#define P1_TEST
#include "reuse.c"
#include <assert.h>
#include <sys/wait.h>

static int fault;
static pthread_barrier_t pause_call;
static __typeof__(&gnutls_aead_cipher_encryptv2) stock;
static _Thread_local int stock_calls;

static int delegate(gnutls_aead_cipher_hd_t h, const void *nonce,
                    size_t nl, const giovec_t *a, int ac,
                    const giovec_t *v, int vc, void *tag, size_t *tl)
{
    stock_calls++;
    return stock(h, nonce, nl, a, ac, v, vc, tag, tl);
}

static void barrier(void)
{
    int ret = pthread_barrier_wait(&pause_call);
    assert(!ret || ret == PTHREAD_BARRIER_SERIAL_THREAD);
}

static int inject(gnutls_aead_cipher_hd_t h, const void *nonce, size_t nl,
                  const void *a, size_t al, size_t tl, const void *src,
                  size_t n, void *dst, size_t *len)
{
    assert(dst == area && src == dst && *len == n+TAG);
    if (fault == 3) {
        barrier();
        barrier();
        pthread_testcancel();
        return gnutls_aead_cipher_encrypt(h, nonce, nl, a, al, tl, src, n, dst, len);
    }
    memset(dst, 0x55, *len);
    if (fault == 1)
        return GNUTLS_E_ENCRYPTION_FAILED;
    --*len;
    return 0;
}

static void fixture(size_t d, uint8_t id, int expected_stock, int error)
{
    uint8_t bytes[16] = {id}, tf[52] = "\xfdSMB", head[64] = "\xfeSMB";
    uint8_t body[16] = {17,0,80}, tag[16] = {0}, zero[16] = {0};
    uint8_t data[DATA_MAX+1], copy[CAP+1];
    size_t n = d+HEADER, tl = TAG;
    assert(d <= sizeof(data));
    struct smb2_signing_key k = {.blob = {bytes, sizeof(bytes)}, .cipher_algo_id = 1};
    gnutls_datum_t key = {.data = bytes, .size = 16};
    assert(!gnutls_aead_cipher_init(&k.cipher_hnd, GNUTLS_CIPHER_AES_128_CCM, &key));
    struct iovec v[] = {{tf,52},{head,64},{body,16},{data,d}}, a = {tf+20,AAD};
    struct scope here = {&k,v,4};
    head[4] = 64;
    head[12] = 8;
    head[16] = 1;
    tf[20] = id;
    for (unsigned j = 0; j < 4; j++) {
        tf[36+j] = n >> (8*j);
        body[4+j] = d >> (8*j);
    }
    memset(data, id, d);
    memcpy(copy, head, 64);
    memcpy(copy+64, body, 16);
    memcpy(copy+HEADER, data, d);
    active = &here;
    assert(!read_size(k.cipher_hnd, tf+20, 11, &a, 1, v+1, 3, data, &tl));
    stock_calls = 0;
    int rc = gnutls_aead_cipher_encryptv2(k.cipher_hnd, tf+20, 11,
                                          &a, 1, v+1, 3, tag, &tl);
    active = NULL;
    assert(stock_calls == expected_stock);
    if (error) {
        assert(rc == GNUTLS_E_ENCRYPTION_FAILED && !memcmp(tag, zero, TAG));
    } else {
        assert(!rc && tl == TAG);
        assert(!gnutls_aead_cipher_decryptv2(k.cipher_hnd, tf+20, 11,
                                            &a, 1, v+1, 3, tag, tl));
    }
    assert(!memcmp(copy, head, 64) && !memcmp(copy+64, body, 16) &&
           !memcmp(copy+HEADER, data, d));
    gnutls_aead_cipher_deinit(k.cipher_hnd);
}

static void cleared(void)
{
    assert(!pthread_mutex_trylock(&lease));
    assert(area && !((uintptr_t)area % 16));
    for (unsigned i = 0; i < CAP; i++)
        assert(!area[i]);
    release();
}

static void *concurrent(void *unused)
{
    (void)unused;
    fixture(DATA_MAX, 9, 0, 0);
    pthread_testcancel();
    return NULL;
}

int main(int argc, char **argv)
{
    int emulated = argc == 2 && !strcmp(argv[1], "--report-emulation");
    assert(argc == 1 || emulated);
    assert(!gnutls_global_init());
    assert(!pthread_atfork(NULL, NULL, reset_creator));
    stock = dlvsym(RTLD_NEXT, "gnutls_aead_cipher_encryptv2", "GNUTLS_3_6_10");
    assert(stock);
    stock_tx = delegate;
    fixture(DATA_MAX, 1, 1, 0);
    enabled = 1;
    int status;
    pid_t cold = fork();
    assert(cold >= 0);
    if (!cold) {
        fixture(DATA_MAX, 40, 0, 0);
        cleared();
        _exit(0);
    }
    assert(waitpid(cold, &status, 0) == cold && WIFEXITED(status) && !WEXITSTATUS(status));
    assert(!area);
    fixture(DATA_MAX+1, 2, 1, 0);
    fail_map = 1;
    fixture(DATA_MAX, 3, 1, 0);
    fail_map = 0;
    assert(!area);
    fail_aad = 1;
    fixture(DATA_MAX, 4, 1, 0);
    fail_aad = 0;
    assert(!area);
    for (fault = 1; fault <= 2; fault++) {
        contiguous = inject;
        fixture(DATA_MAX, 4+fault, 0, 1);
        assert(!area);
    }
    contiguous = gnutls_aead_cipher_encrypt;
    fixture(DATA_MAX, 7, 0, 0);
    cleared();
    uint8_t *previous = area;
    fixture(1, 8, 0, 0);
    assert(area == previous);
    cleared();

    /* Hold the private extent with a live operation. Another key must
     * complete on stock. Cancellation may take effect only after cleanup. */
    contiguous = inject;
    fault = 3;
    pthread_t thread;
    void *result;
    assert(!pthread_barrier_init(&pause_call, NULL, 2));
    assert(!pthread_create(&thread, NULL, concurrent, NULL));
    barrier();
    fixture(DATA_MAX, 10, 1, 0);
    assert(!pthread_cancel(thread));
    barrier();
    assert(!pthread_join(thread, &result) && result == PTHREAD_CANCELED);
    assert(!pthread_barrier_destroy(&pause_call));
    contiguous = gnutls_aead_cipher_encrypt;
    cleared();

    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        unsigned char vec;
        int mapped = mincore(previous, 4096, &vec);
        if (mapped == 0 && emulated) {
            fputs("QEMU still maps the wiped extent after fork. "
                  "DONTFORK unqualified on target. Child must use stock.\n", stderr);
            cleared();
        } else {
            assert(mapped == -1 && errno == ENOMEM);
        }
        assert(!pthread_mutex_trylock(&lease));
        assert(!creator && !local_cache() && !active);
        release();
        fixture(DATA_MAX, 11, 1, 0);
        fixture(1, 12, 1, 0);
        shutdown_cache();
        _exit(0);
    }
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && !WEXITSTATUS(status));
    assert(area == previous);
    cleared();
    fixture(65536, 12, 0, 0);
    cleared();
    shutdown_cache();
    assert(!area);
    gnutls_global_deinit();
    puts("P1 fallback, fault, zeroing, cancellation, contention, fork OK");
}
