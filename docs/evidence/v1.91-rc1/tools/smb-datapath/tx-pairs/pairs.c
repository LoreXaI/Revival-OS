/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Synthetic TX only. Never linked into smbd or the listener DSO. */
#define _GNU_SOURCE
#define UNIT_TEST
#include "../tx-buffers/stream.h"
#include <assert.h>
#include <inttypes.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

enum { FULL = 8388608, MAX_CALLS = 260 };
enum scenario { OK, CANCEL, SIBLING };
static pthread_barrier_t rendezvous;
static _Thread_local struct {
    enum scenario scenario;
    size_t calls, lengths[MAX_CALLS];
} observed;

static void synchronize(void)
{
    int rc = pthread_barrier_wait(&rendezvous);
    assert(!rc || rc == PTHREAD_BARRIER_SERIAL_THREAD);
}

/* Linker probe records only lengths. Both workers reach the end of their
 * first batch before the test cancels one of the requests. */
extern __typeof__(ccm_aes128_encrypt) __real_nettle_ccm_aes128_encrypt;
void __wrap_nettle_ccm_aes128_encrypt(struct ccm_aes128_ctx *ctx, size_t n,
                                      uint8_t *dst, const uint8_t *src)
{
    assert(dst == src && observed.calls < MAX_CALLS);
    observed.lengths[observed.calls++] = n;
    __real_nettle_ccm_aes128_encrypt(ctx, n, dst, src);
    if (observed.calls == 3 && observed.scenario != OK) {
        synchronize();
        if (observed.scenario == CANCEL)
            fail_batch = 2;
    }
}

static uint64_t cpu_ns(void)
{
    struct timespec t;
    assert(!clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t));
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static size_t copy_vectors(struct iovec *dst, const struct iovec *src)
{
    size_t copied = 0;
    for (int i = 0; i < 3; ++i) {
        assert(dst[i].iov_len == src[i].iov_len);
        memcpy(dst[i].iov_base, src[i].iov_base, src[i].iov_len);
        copied += src[i].iov_len;
    }
    return copied;
}

static void trial(size_t read_bytes, size_t limit, unsigned serial,
                  int staged, enum scenario scenario)
{
    const size_t n = read_bytes + 80;
    const size_t batches = (n + limit - 1) / limit;
    uint8_t key_bytes[16] = {0x42, 0x11}, aad[32] = {0};
    uint8_t tag[16] = {0}, zero[16] = {0};
    uint8_t *plain = malloc(n), *reference = malloc(n+16);
    uint8_t *response = malloc(n), *tmp = staged ? malloc(n) : NULL;
    assert(plain && reference && response && (!staged || tmp));
    memcpy(aad, &serial, sizeof(serial));
    for (unsigned i = 0; i < 4; ++i)
        aad[16+i] = n >> (i*8);
    aad[22] = 1;
    for (size_t i = 0; i < n; ++i)
        plain[i] = (uint8_t)(i * 19 + read_bytes);
    memcpy(response, plain, n);

    gnutls_datum_t key = {.data = key_bytes, .size = 16};
    gnutls_aead_cipher_hd_t h;
    size_t len = n + 16;
    assert(!gnutls_aead_cipher_init(&h, GNUTLS_CIPHER_AES_128_CCM, &key));
    assert(!gnutls_aead_cipher_encrypt(h, aad, 11, aad, 32, 16, plain, n,
                                       reference, &len) && len == n+16);
    gnutls_aead_cipher_deinit(h);

    struct iovec original[] = {{response,64}, {response+64,16}, {response+80,read_bytes}};
    uint8_t *p = staged ? tmp : response;
    struct iovec work[] = {{p,64}, {p+64,16}, {p+80,read_bytes}};
    struct metrics m = {0};
    observed.scenario = scenario;
    observed.calls = fail_batch = 0;
    size_t copied = 0;
    uint64_t start = cpu_ns();
    if (staged)
        copied += copy_vectors(work, original);
    uint64_t before = cpu_ns();
    int rc = stream(key_bytes, aad, aad, work, 3, n, limit, tag, &m);
    uint64_t after = cpu_ns();
    if (!rc && staged)
        copied += copy_vectors(original, work);
    uint64_t end = cpu_ns();
    assert(start <= before && before <= after && after <= end);
    assert(!m.allocations && !m.copies && m.calls == observed.calls);
    assert(observed.lengths[0] == 64 && observed.lengths[1] == 16);
    assert(observed.lengths[2] == limit-80);
    if (scenario == CANCEL) {
        assert(rc == GNUTLS_E_ENCRYPTION_FAILED && m.batches == 2 && m.calls == 3);
        assert(!memcmp(tag, zero, 16) && !memcmp(p, reference, limit));
        assert(!memcmp(p+limit, plain+limit, n-limit));
        if (staged)
            assert(copied == n && !memcmp(response, plain, n));
    } else {
        assert(!rc && m.batches == batches && m.calls == batches+2);
        assert(!memcmp(response, reference, n) && !memcmp(tag, reference+n, 16));
        assert(copied == (staged ? 2*n : 0));
        for (size_t i = 3; i < observed.calls; ++i) {
            size_t left = n - (i-2)*limit;
            assert(observed.lengths[i] == (left < limit ? left : limit));
        }
        if (scenario == OK) {
            printf("%zu,%zu,%s,%zu,%zu,%zu,%zu,%zu,%zu,%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                   read_bytes, limit, staged ? "staged" : "direct", copied,
                   m.peak + (staged ? n : 0), m.batches, m.calls,
                   observed.lengths[2], observed.lengths[m.calls-1],
                   before-start, after-before, end-after);
        }
    }
    /* No socket or send queue. Discard both private buffers on every exit. */
    free(tmp);
    free(response);
    free(reference);
    free(plain);
}

struct request { unsigned serial; int staged; enum scenario scenario; };

static void *worker(void *arg)
{
    struct request *r = arg;
    trial(262145, 98304, r->serial, r->staged, r->scenario);
    return NULL;
}

int main(void)
{
    assert(!gnutls_global_init());
    unsigned serial = 0;
    assert(!pthread_barrier_init(&rendezvous, NULL, 2));
    for (int i = 0; i < 2; ++i) {
        struct request r[] = {{serial+1, i, CANCEL}, {serial+2, !i, SIBLING}};
        serial += 2;
        pthread_t threads[2];
        for (int j = 0; j < 2; ++j)
            assert(!pthread_create(&threads[j], NULL, worker, &r[j]));
        for (int j = 0; j < 2; ++j)
            assert(!pthread_join(threads[j], NULL));
    }
    assert(!pthread_barrier_destroy(&rendezvous));
    puts("read_B,limit_B,path,copied_B,workspace_B,batches,calls,first_data_B,last_data_B,"
         "before_cpu_ns,stream_cpu_ns,after_cpu_ns");
    size_t sizes[] = {131072, 131073, 262144, FULL};
    for (size_t k = 1; k <= 4; ++k)
        for (size_t i = 0; i < sizeof(sizes)/sizeof(*sizes); ++i)
            for (int j = 0; j < 2; ++j)
                trial(sizes[i], k*32768, ++serial, j ^ ((i+k)&1), OK);
    gnutls_global_deinit();
    return 0;
}
