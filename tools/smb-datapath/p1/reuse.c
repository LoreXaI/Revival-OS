/* SPDX-License-Identifier: GPL-3.0-or-later */
/* P1, pinned private r4 listener only. No library or provider modifications. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "lab.h"

enum { DATA_MAX = 120 * 1024, HEADER = 64 + 16, TAG = 16, AAD = 32,
       CAP = HEADER + DATA_MAX + TAG };
_Static_assert(CAP == 122976, "P1 workspace size");

struct scope {
    struct smb2_signing_key *key;
    struct iovec *vector;
    int count;
};
static _Thread_local const struct scope *active;
static __typeof__(&smb2_signing_encrypt_pdu) samba_tx;
static __typeof__(&gnutls_aead_cipher_encryptv2) stock_tx;
static int enabled, diagnostic = -1;
static struct stat identity;

/* A single anonymous extent per worker. Only the lease holder accesses it.
 * The mutex predates gathering and is independent of every provider lock.
 * No handle, session identifier or key is stored here. */
static pthread_mutex_t lease = PTHREAD_MUTEX_INITIALIZER;
static uint8_t *area;
static volatile sig_atomic_t creator;

static void reset_creator(void)
{
    /* No lock, allocation or syscall in this child callback. This also
     * invalidates an old process identifier across multiple forks. */
    creator = 0;
}

/* Linux private mapping. A quiescent fork does not inherit its pages.
 * Never dereference or munmap a stale address in the child. If the lease
 * was busy in another thread at fork, trylock fails closed to stock. */
static int local_cache(void)
{
    pid_t pid = getpid();
    /* A child of a warm worker must never acquire a second cache, even
     * where emulation acknowledges DONTFORK without removing the mapping.
     * Its inherited (possibly stale) address is never used. */
    if (area && creator != pid)
        return 0;
    creator = pid;
    return 1;
}

static void discard(void)
{
    if (area && munmap(area, CAP))
        _exit(75);
    area = NULL;
}

static void release(void)
{
    if (pthread_mutex_unlock(&lease))
        _exit(75);
}

static void __attribute__((destructor)) shutdown_cache(void)
{
    /* The loader must not unload this preload DSO while workers run.
     * At process exit the OS reclaims even a busy allocation. */
    if (!pthread_mutex_trylock(&lease)) {
        if (local_cache())
            discard();
        release();
    }
}

#ifndef P1_TEST
static void __attribute__((constructor)) configure(void)
{
    const char *mode = secure_getenv("REVIVAL_SMB_P1");
    const char *path = secure_getenv("REVIVAL_SMB_P1_LOG");
    samba_tx = dlvsym(RTLD_NEXT, "smb2_signing_encrypt_pdu",
                      "SAMBA_4.22.11_PRIVATE_SAMBA");
    stock_tx = dlvsym(RTLD_NEXT, "gnutls_aead_cipher_encryptv2", "GNUTLS_3_6_10");
    if (!stock_tx)
        _exit(70);
    if (!mode || !samba_tx)
        return;
    if (strcmp(gnutls_check_version(NULL), "3.8.13") ||
        secure_getenv("REVIVAL_SMB_TX") || sysconf(_SC_PAGESIZE) != 4096)
        _exit(71);
    if (!strcmp(mode, "reuse"))
        enabled = !pthread_atfork(NULL, NULL, reset_creator);
    else if (strcmp(mode, "stock"))
        _exit(72);
    if (!path)
        return;
    diagnostic = open(path, O_WRONLY | O_APPEND | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (diagnostic < 0 || fstat(diagnostic, &identity) || !S_ISREG(identity.st_mode) ||
        (identity.st_mode & 0777) != 0600 || identity.st_nlink != 1 ||
        identity.st_uid != geteuid())
        _exit(73);
}
#endif

NTSTATUS smb2_signing_encrypt_pdu(struct smb2_signing_key *k,
                                 struct iovec *v, int count)
{
    if (!samba_tx)
        _exit(74);
    const struct scope here = {k, v, count};
    const struct scope *outer = active;
    active = &here;
    NTSTATUS status = samba_tx(k, v, count);
    active = outer;
    return status;
}

static uint32_t le32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

/* Return the exact message length or zero to delegate to the original API.
 * The pinned Samba caller owns writable vectors and stack tag variables. */
static size_t read_size(gnutls_aead_cipher_hd_t h, const void *nonce, size_t nl,
                        const giovec_t *a, int ac, const giovec_t *v, int vc,
                        void *tag, size_t *tl)
{
    if (!active || active->count != 4 || !active->vector || vc != 3 ||
        v != active->vector + 1 || !a || ac != 1 || !tag || !tl || *tl != TAG)
        return 0;
    const struct smb2_signing_key *k = active->key;
    if (!k || !k->blob.data || k->blob.length != 16 || k->cipher_algo_id != 1 ||
        !h || h != k->cipher_hnd || gnutls_fips140_mode_enabled())
        return 0;
    const struct iovec *tf = active->vector;
    const uint8_t *p = tf->iov_base, *head = v[0].iov_base, *body = v[1].iov_base;
    size_t n = v[2].iov_len;
    if (tf->iov_len != 52 || v[0].iov_len != 64 || v[1].iov_len != 16 ||
        !n || n > DATA_MAX)
        return 0;
    struct iovec spans[] = {tf[0], v[0], v[1], v[2], {tag,TAG}, {tl,sizeof(*tl)}};
    for (unsigned i = 0; i < sizeof(spans)/sizeof(*spans); i++) {
        uintptr_t x = (uintptr_t)spans[i].iov_base;
        if (!x || x > UINTPTR_MAX - spans[i].iov_len)
            return 0;
        for (unsigned j = 0; j < i; j++) {
            uintptr_t y = (uintptr_t)spans[j].iov_base;
            if (x < y + spans[j].iov_len && y < x + spans[i].iov_len)
                return 0;
        }
    }
    if (memcmp(p, "\xfdSMB", 4) || nonce != p+20 || nl != 11 ||
        a->iov_base != nonce || a->iov_len != AAD || le32(p+36) != n+HEADER ||
        memcmp(head, "\xfeSMB", 4) || head[4] != 64 || head[5] ||
        le32(head+8) || head[12] != 8 || head[13] || !(head[16] & 1) ||
        le32(head+20) || body[0] != 17 || body[1] || body[2] != HEADER ||
        le32(body+4) != n)
        return 0;
    return n + HEADER;
}

struct sample { uint64_t cpu; long faults; };
static struct sample sample(void)
{
    struct rusage r;
    struct timespec t;
    if (diagnostic < 0 || getrusage(RUSAGE_THREAD, &r) ||
        clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t))
        return (struct sample){0,-1};
    return (struct sample){(uint64_t)t.tv_sec*1000000000+t.tv_nsec, r.ru_minflt};
}

static void report(const char *route, size_t n, int rc, struct sample *s)
{
    struct stat st;
    char line[320];
    int len = snprintf(line, sizeof(line), "%s,%zu,%d", route, n, rc);
    for (unsigned i = 0; i < 6; i++) {
        if (len <= 0 || (size_t)len >= sizeof(line))
            return;
        int add = snprintf(line+len, sizeof(line)-len, ",%" PRIu64 ",%ld",
                           s[i].cpu, s[i].faults);
        if (add < 0)
            return;
        len += add;
    }
    if (len <= 0 || (size_t)len >= sizeof(line) || fstat(diagnostic, &st) ||
        identity.st_dev != st.st_dev || identity.st_ino != st.st_ino ||
        st.st_nlink != 1 || st.st_size < 0 || st.st_size > 1048576-len-1)
        return;
    line[len++] = '\n';
    ssize_t written = write(diagnostic, line, len);
    (void)written; /* The independent reducer must require complete coverage. */
}

#ifdef P1_TEST
static int fail_map, fail_aad;
static __typeof__(&gnutls_aead_cipher_encrypt) contiguous = gnutls_aead_cipher_encrypt;
#else
#define contiguous gnutls_aead_cipher_encrypt
#endif

static uint8_t *acquire(void)
{
#ifdef P1_TEST
    if (fail_map)
        return NULL;
#endif
    void *p = mmap(NULL, CAP, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED)
        return NULL;
    if (!p || madvise(p, CAP, MADV_DONTFORK) || madvise(p, CAP, MADV_DONTDUMP)) {
        if (munmap(p, CAP))
            _exit(75);
        return NULL;
    }
    return p;
}

int gnutls_aead_cipher_encryptv2(gnutls_aead_cipher_hd_t h, const void *nonce,
                                 size_t nl, const giovec_t *a, int ac,
                                 const giovec_t *v, int vc, void *tag, size_t *tl)
{
    int saved = errno;
    size_t n = read_size(h, nonce, nl, a, ac, v, vc, tag, tl);
    if (!n) {
        errno = saved;
        return stock_tx(h, nonce, nl, a, ac, v, vc, tag, tl);
    }
    struct sample s[6] = {sample()};
    const char *route = "stock";
    int old, rc;
    if (!enabled)
        goto stock;
    route = "unavailable";
    if (pthread_setcancelstate(PTHREAD_CANCEL_DISABLE, &old))
        goto stock;
    if (pthread_mutex_trylock(&lease)) {
        route = "busy";
        goto restore;
    }
    if (!local_cache()) {
        route = "fork";
        goto unlock;
    }
    int fresh = !area;
    if (!area)
        area = acquire();
    if (!area)
        goto unlock;
    /* Keep the distinct auth store and the original single contiguous AEAD
     * entry. Only the message store and its tag growth use the cached area. */
    uint8_t *aad = gnutls_realloc(NULL, AAD);
#ifdef P1_TEST
    if (fail_aad) {
        gnutls_free(aad);
        aad = NULL;
    }
#endif
    if (!aad) {
        discard();
        goto unlock;
    }
    route = fresh ? "new" : "reuse";
    memcpy(aad, nonce, AAD);
    s[1] = sample();
    memcpy(area, v[0].iov_base, 64);
    memcpy(area+64, v[1].iov_base, 16);
    memcpy(area+HEADER, v[2].iov_base, n-HEADER);
    s[2] = sample();
    size_t len = n+TAG;
    errno = saved;
    rc = contiguous(h, nonce, nl, aad, AAD, TAG, area, n, area, &len);
    int out = errno;
    s[3] = sample();
    if (!rc && len == n+TAG) {
        memcpy(v[0].iov_base, area, 64);
        memcpy(v[1].iov_base, area+64, 16);
        memcpy(v[2].iov_base, area+HEADER, n-HEADER);
        memcpy(tag, area+n, TAG);
        *tl = TAG;
    } else if (rc >= 0) {
        rc = GNUTLS_E_ENCRYPTION_FAILED;
    }
    s[4] = sample();
    explicit_bzero(area, n+TAG);
    gnutls_free(aad);
    if (rc)
        discard();
    release();
    if (pthread_setcancelstate(old, NULL))
        _exit(75);
    goto done;
unlock:
    release();
restore:
    if (pthread_setcancelstate(old, NULL))
        _exit(75);
stock:
    errno = saved;
    rc = stock_tx(h, nonce, nl, a, ac, v, vc, tag, tl);
    out = errno;
done:
    if (diagnostic >= 0) {
        s[5] = sample();
        report(route, n, rc, s);
    }
    errno = out;
    return rc;
}
