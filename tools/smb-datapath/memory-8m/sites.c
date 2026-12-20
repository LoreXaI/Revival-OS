/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Passive B1 observer, only for the pinned ARM r4 listener. No buffer contents
 * read by the observer. Never log addresses, thread ids or caller locations. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <time.h>
#include <unistd.h>

#if !defined(__arm__) || __SIZEOF_POINTER__ != 4
#error r4 ARM EABI only
#endif

enum { PAGE = 4096, MAX_RECORDS = 256 };
enum site { AAD_ALLOC, AAD_COPY, MESSAGE_ALLOC, HEAD, BODY, DATA, GROW, CONTIGUOUS,
            HEAD_OUT, BODY_OUT, DATA_OUT, TAG_OUT, AAD_FREE, MESSAGE_FREE, COUNT };
typedef int (*vector_fn)(void *, const void *, size_t, const struct iovec *,
                         int, const struct iovec *, int, void *, size_t *);
typedef int (*flat_fn)(void *, const void *, size_t, const void *, size_t, size_t,
                       const void *, size_t, void *, size_t *);
typedef void *(*resize_fn)(void *, size_t);
typedef void (*release_fn)(void *);
static vector_fn vector_tx;
static flat_fn flat_tx;
static resize_fn resize;
static release_fn release;
static uintptr_t libbase;
static int fd = -1;
static struct stat identity;

struct call {
    uintptr_t aad, initial, grown;
    const struct iovec *iov;
    unsigned next, file_bytes, message;
    int bad;
    long minor[COUNT];
    int resident[6]; /* whole message at allocation, after head, after body,
                      * after data, after growth, and original data at copy */
};
struct history {
    pid_t worker;
    unsigned serial;
    uintptr_t initial, grown, source;
};
#define TLS static _Thread_local __attribute__((tls_model("initial-exec")))
TLS struct call *current;
TLS struct history previous;
#define SITE_PC ((uintptr_t)__builtin_extract_return_addr(__builtin_return_address(0)) - libbase)

/* The exported GnuTLS objects are function pointers. No editing library data
 * or relocation tables. Before constructors the r4 default for realloc is
 * realloc(p, max(n,1)), verified in the pinned binary. */
static void *observe_resize(void *, size_t);
static void observe_free(void *);
resize_fn gnutls_realloc = observe_resize;
release_fn gnutls_free = observe_free;

/* r4 libc's checked entry compares the bounds and branches directly to its
 * own memcpy. Binding to that entry avoids recursive symbol resolution. */
extern void *checked_copy(void *, const void *, size_t, size_t) __asm__("__memcpy_chk");

static int residency(uintptr_t start, size_t n)
{
    size_t off = start % PAGE;
    unsigned char state[32] = {0};
    size_t pages = (off + n + PAGE - 1) / PAGE;
    if (!start || !n || pages > sizeof(state) ||
        mincore((void *)(start - off), off + n, state))
        return -1;
    int count = 0;
    for (size_t i = 0; i < pages; ++i)
        count += state[i] & 1;
    return count;
}

static long begin(struct call *c, unsigned site)
{
    struct rusage r;
    if (site != c->next || site >= COUNT || getrusage(RUSAGE_THREAD, &r)) {
        c->bad = 1;
        return -1;
    }
    return r.ru_minflt;
}

static void end(struct call *c, long start)
{
    struct rusage r;
    if (start < 0 || c->next >= COUNT || getrusage(RUSAGE_THREAD, &r) || r.ru_minflt < start)
        c->bad = 1;
    else
        c->minor[c->next++] = r.ru_minflt - start;
}

static __attribute__((noinline)) void *observe_resize(void *p, size_t n)
{
    struct call *c = current;
    if (!resize)
        return realloc(p, n ? n : 1);
    if (!c || (SITE_PC != 0x75f74 && SITE_PC != 0x75e38))
        return resize(p, n);
    int saved = errno;
    unsigned site = SITE_PC == 0x75e38 ? GROW : n == 32 ? AAD_ALLOC : MESSAGE_ALLOC;
    if (site == GROW ? ((uintptr_t)p != c->initial || n != c->message+16)
                     : (p || n != (site == AAD_ALLOC ? 32 : c->message)))
        c->bad = 1;
    long before = begin(c, site);
    errno = saved;
    void *result = resize(p, n);
    saved = errno;
    end(c, before);
    if (!result)
        c->bad = 1;
    else if (site == AAD_ALLOC)
        c->aad = (uintptr_t)result;
    else if (site == MESSAGE_ALLOC) {
        c->initial = (uintptr_t)result;
        c->resident[0] = residency(c->initial, c->message);
    } else {
        c->grown = (uintptr_t)result;
        c->resident[4] = residency(c->grown, c->message+16);
    }
    errno = saved;
    return result;
}

static __attribute__((noinline)) void observe_free(void *p)
{
    struct call *c = current;
    if (!release) {
        free(p);
        return;
    }
    if (!c || (SITE_PC != 0x788ac && SITE_PC != 0x788b8)) {
        release(p);
        return;
    }
    int saved = errno;
    unsigned site = SITE_PC == 0x788ac ? AAD_FREE : MESSAGE_FREE;
    if ((uintptr_t)p != (site == AAD_FREE ? c->aad : c->grown))
        c->bad = 1;
    long before = begin(c, site);
    errno = saved;
    release(p);
    saved = errno;
    end(c, before);
    errno = saved;
}

void *memcpy(void *dst, const void *src, size_t n)
{
    struct call *c = current;
    uintptr_t pc = SITE_PC;
    if (!c || (pc != 0x75fc4 && pc != 0x760f8 && pc != 0x78890))
        return checked_copy(dst, src, n, SIZE_MAX);
    int saved = errno;
    unsigned site;
    if (pc == 0x78890) {
        site = TAG_OUT;
        if ((uintptr_t)src != c->grown + c->message || n != 16)
            c->bad = 1;
    } else if (pc == 0x75fc4 && n == 32) {
        site = AAD_COPY;
        if ((uintptr_t)dst != c->aad)
            c->bad = 1;
    } else {
        unsigned i = n == 64 ? 0 : n == 16 ? 1 : 2;
        unsigned off = i == 0 ? 0 : i == 1 ? 64 : 80;
        int gather = pc == 0x75fc4;
        site = (gather ? HEAD : HEAD_OUT) + i;
        if (n != c->iov[i].iov_len || (gather ? src : dst) != c->iov[i].iov_base ||
            (uintptr_t)(gather ? dst : src) != (gather ? c->initial : c->grown) + off)
            c->bad = 1;
        if (site == DATA)
            c->resident[5] = residency((uintptr_t)c->iov[2].iov_base, c->file_bytes);
    }
    long before = begin(c, site);
    errno = saved;
    void *result = checked_copy(dst, src, n, SIZE_MAX);
    saved = errno;
    end(c, before);
    if (site >= HEAD && site <= DATA && !c->bad)
        c->resident[site - HEAD + 1] = residency(c->initial, c->message);
    errno = saved;
    return result;
}

int gnutls_aead_cipher_encrypt(void *h, const void *nonce, size_t nl, const void *auth,
                              size_t al, size_t tl, const void *in, size_t n,
                              void *out, size_t *len)
{
    struct call *c = current;
    if (!c || SITE_PC != 0x78834)
        return flat_tx(h, nonce, nl, auth, al, tl, in, n, out, len);
    int saved = errno;
    if (in != out || (uintptr_t)in != c->grown || n != c->message || tl != 16 ||
        (uintptr_t)auth != c->aad || al != 32)
        c->bad = 1;
    long before = begin(c, CONTIGUOUS);
    errno = saved;
    int result = flat_tx(h, nonce, nl, auth, al, tl, in, n, out, len);
    saved = errno;
    end(c, before);
    errno = saved;
    return result;
}

static uint64_t stamp(clockid_t type)
{
    struct timespec t;
    return clock_gettime(type, &t) ? 0 : (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void __attribute__((constructor)) configure(void)
{
    const char *path = secure_getenv("REVIVAL_SMB_AEAD_TIMINGS");
    Dl_info info;
    vector_tx = (vector_fn)dlvsym(RTLD_NEXT, "gnutls_aead_cipher_encryptv2", "GNUTLS_3_6_10");
    flat_tx = (flat_fn)dlvsym(RTLD_NEXT, "gnutls_aead_cipher_encrypt", "GNUTLS_3_4");
    resize_fn *r = dlvsym(RTLD_NEXT, "gnutls_realloc", "GNUTLS_3_4");
    release_fn *f = dlvsym(RTLD_NEXT, "gnutls_free", "GNUTLS_3_4");
    if (!vector_tx || !flat_tx || !r || !f || !*r || !*f ||
        !dladdr((void *)vector_tx, &info) || sysconf(_SC_PAGESIZE) != PAGE)
        _exit(70);
    libbase = (uintptr_t)info.dli_fbase;
    if ((uintptr_t)vector_tx - libbase != 0x78634 || (uintptr_t)flat_tx - libbase != 0x77c24 ||
        (uintptr_t)*r - libbase != 0xab0f0 || *f != free ||
        gnutls_realloc != observe_resize || gnutls_free != observe_free)
        _exit(72);
    resize = *r;
    release = *f;
    if (!path)
        return;
    fd = open(path, O_WRONLY | O_APPEND | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0 || fstat(fd, &identity) || !S_ISREG(identity.st_mode) ||
        (identity.st_mode & 0777) != 0600 || identity.st_nlink != 1 || identity.st_uid != geteuid())
        _exit(71);
}

int gnutls_aead_cipher_encryptv2(void *h, const void *nonce, size_t nl, const struct iovec *a,
                                int ac, const struct iovec *v, int n, void *tag, size_t *tl)
{
    if (fd < 0 || current || n != 3 || !v || !tl || *tl != 16 || nl != 11 ||
        !a || ac != 1 || a[0].iov_len != 32 || v[0].iov_len != 64 || v[1].iov_len != 16 ||
        (v[2].iov_len != 122880 && v[2].iov_len != 65536))
        return vector_tx(h, nonce, nl, a, ac, v, n, tag, tl);
    int saved = errno;
    pid_t pid = getpid();
    if (previous.worker != pid)
        previous = (struct history){.worker = pid};
    if (previous.serial >= MAX_RECORDS) {
        errno = saved;
        return vector_tx(h, nonce, nl, a, ac, v, n, tag, tl);
    }
    struct call c = {.iov = v, .file_bytes = v[2].iov_len, .message = v[2].iov_len + 80};
    struct rusage t0 = {0}, t1 = {0}, blank = {0};
    struct stat s;
    char line[496];
    uintptr_t source = (uintptr_t)v[2].iov_base;
    c.bad |= getrusage(RUSAGE_THREAD, &blank);
    (void)stamp(CLOCK_MONOTONIC);
    (void)stamp(CLOCK_THREAD_CPUTIME_ID);
    c.bad |= getrusage(RUSAGE_THREAD, &t0);
    uint64_t start = stamp(CLOCK_MONOTONIC);
    uint64_t cpu = stamp(CLOCK_THREAD_CPUTIME_ID);
    current = &c;
    errno = saved;
    int rc = vector_tx(h, nonce, nl, a, ac, v, n, tag, tl);
    saved = errno;
    current = NULL;
    uint64_t cpu_end = stamp(CLOCK_THREAD_CPUTIME_ID);
    uint64_t finish = stamp(CLOCK_MONOTONIC);
    c.bad |= getrusage(RUSAGE_THREAD, &t1);
    if (!start || !cpu || cpu_end < cpu || finish < start || c.next != COUNT)
        c.bad = 1;
    unsigned serial = ++previous.serial;
    int len = snprintf(line, sizeof(line),
                       "%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%u,3,%d,%u,%d,%u,"
                       "%u,%u,%u,%d,%d,%d,%d,%d,"
                       "%d,%d,%d,%d,%d,%d,%ld,%ld,%ld",
                       start, finish, cpu_end-cpu, c.message, rc, serial, !!c.bad, c.next,
                       source % PAGE, c.initial % PAGE, c.grown % PAGE,
                       source == previous.source, c.initial == previous.initial,
                       c.initial == previous.grown, c.grown == previous.grown, c.initial != c.grown,
                       c.resident[0], c.resident[1], c.resident[2],
                       c.resident[3], c.resident[4], c.resident[5],
                       t0.ru_minflt-blank.ru_minflt, t1.ru_minflt-t0.ru_minflt, t1.ru_majflt-t0.ru_majflt);
    for (unsigned i = 0; i < COUNT && len > 0 && (size_t)len < sizeof(line); ++i) {
        int added = snprintf(line+len, sizeof(line)-len, ",%ld", c.minor[i]);
        len = added > 0 ? len + added : -1;
    }
    previous.source = source;
    previous.initial = c.initial;
    previous.grown = c.grown;
    if (len > 0 && (size_t)len < sizeof(line) && !fstat(fd, &s) &&
        s.st_ino == identity.st_ino && s.st_dev == identity.st_dev &&
        s.st_nlink == 1 && s.st_size >= 0 && s.st_size <= 131072-len-1) {
        line[len++] = '\n';
        ssize_t written = write(fd, line, len);
        if (written != len)
            previous.serial = MAX_RECORDS;
    }
    errno = saved;
    return rc;
}
