/* SPDX-License-Identifier: GPL-2.0-or-later */
/* B1. Derived from the K5 aead-timing observer. Timing and faults of the existing GnuTLS in-place encryption API on Linux. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/resource.h>
#include <sys/uio.h>
#include <time.h>
#include <unistd.h>

typedef int (*encrypt_fn)(void *, const void *, size_t, const struct iovec *,
                          int, const struct iovec *, int, void *, size_t *);
static encrypt_fn real_encrypt;
typedef int (*contiguous_fn)(void *, const void *, size_t, const void *,
                             size_t, size_t, const void *, size_t, void *, size_t *);
static contiguous_fn real_contiguous;

struct nested_call {
    struct rusage before, after;
    size_t bytes;
    unsigned count;
    int failed;
};

static _Thread_local struct nested_call *active;

/* Only the synchronous nested call on the same thread belongs to this
 * measurement. The probe never inspects any of the borrowed buffers. */
int gnutls_aead_cipher_encrypt(void *handle, const void *nonce, size_t nonce_len,
                               const void *auth, size_t auth_len, size_t tag_size,
                               const void *plain, size_t plain_len, void *out, size_t *out_len)
{
    int saved = errno;
    struct nested_call *n = active;
    if (n) {
        ++n->count;
        n->bytes = plain_len;
        n->failed |= getrusage(RUSAGE_THREAD, &n->before);
    }
    errno = saved;
    int rc = real_contiguous(handle, nonce, nonce_len, auth, auth_len, tag_size,
                             plain, plain_len, out, out_len);
    saved = errno;
    if (n)
        n->failed |= getrusage(RUSAGE_THREAD, &n->after);
    errno = saved;
    return rc;
}
static int trace_fd = -1;
static struct stat trace_identity;
static _Thread_local int trace_failed;

static uint64_t now_ns(clockid_t clock)
{
    struct timespec time;
    if (clock_gettime(clock, &time))
        return 0;
    return (uint64_t)time.tv_sec * 1000000000 + time.tv_nsec;
}

static void __attribute__((constructor)) configure(void)
{
    const char *path = secure_getenv("REVIVAL_SMB_AEAD_TIMINGS");

    real_encrypt = (encrypt_fn)dlsym(RTLD_NEXT, "gnutls_aead_cipher_encryptv2");
    real_contiguous = (contiguous_fn)dlsym(RTLD_NEXT, "gnutls_aead_cipher_encrypt");
    if (!real_encrypt || !real_contiguous)
        _exit(70);
    if (!path)
        return;

    trace_fd = open(path, O_WRONLY | O_APPEND | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (trace_fd < 0 || fstat(trace_fd, &trace_identity) ||
        !S_ISREG(trace_identity.st_mode) || (trace_identity.st_mode & 0777) != 0600 ||
        trace_identity.st_nlink != 1 || trace_identity.st_uid != geteuid())
        _exit(71);
}

int gnutls_aead_cipher_encryptv2(void *handle, const void *nonce, size_t nonce_len,
                                 const struct iovec *auth, int auth_count,
                                 const struct iovec *iov, int count,
                                 void *tag, size_t *tag_size)
{
    uint64_t start, finish, cpu_start, cpu_finish, bytes = 0;
    int rc, outgoing_errno, incoming_errno = errno;
    struct rusage p0 = {0}, t0 = {0}, t1 = {0}, p1 = {0};
    int failed;
    struct nested_call n = {0};
    struct nested_call *parent = active;
    struct rusage empty = {0};
    char line[416];
    int length;
    struct stat file;

    if (trace_fd < 0 || trace_failed) {
        errno = incoming_errno;
        return real_encrypt(handle, nonce, nonce_len, auth, auth_count,
                            iov, count, tag, tag_size);
    }
    for (int i = 0; iov && i < count; i++)
        bytes += iov[i].iov_len;

    /* Outer process brackets enclose the inner thread brackets.
     * A failed sample must not change the provider call or its errno.
     * Missing or partial rows invalidate the run in the offline reducer. */
    /* The empty interval samples the two clocks and a thread usage read
     * without calling GnuTLS. Report it separately, never subtract it. */
    active = &n;
    failed = getrusage(RUSAGE_SELF, &p0);
    failed |= getrusage(RUSAGE_THREAD, &empty);
    (void)now_ns(CLOCK_MONOTONIC);
    (void)now_ns(CLOCK_THREAD_CPUTIME_ID);
    failed |= getrusage(RUSAGE_THREAD, &t0);
    start = now_ns(CLOCK_MONOTONIC);
    cpu_start = now_ns(CLOCK_THREAD_CPUTIME_ID);
    errno = incoming_errno;
    rc = real_encrypt(handle, nonce, nonce_len, auth, auth_count, iov, count,
                      tag, tag_size);
    outgoing_errno = errno;
    active = parent;
    failed |= n.failed;
    cpu_finish = now_ns(CLOCK_THREAD_CPUTIME_ID);
    finish = now_ns(CLOCK_MONOTONIC);
    failed |= getrusage(RUSAGE_THREAD, &t1);
    failed |= getrusage(RUSAGE_SELF, &p1);
    if (!failed && start && finish >= start && cpu_start && cpu_finish >= cpu_start) {
        length = snprintf(line, sizeof(line),
                          "%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%d,%d,%ld,%ld,%ld,%ld,%ld,%ld,%ld,%ld,%u,%zu,%ld,%ld,%ld,%ld,%ld,%ld\n",
                          start, finish, cpu_finish - cpu_start, bytes, count, rc,
                          p0.ru_minflt, t0.ru_minflt, t1.ru_minflt, p1.ru_minflt,
                          p0.ru_majflt, t0.ru_majflt, t1.ru_majflt, p1.ru_majflt,
                          n.count, n.bytes, n.before.ru_minflt, n.after.ru_minflt,
                          n.before.ru_majflt, n.after.ru_majflt,
                          empty.ru_minflt, empty.ru_majflt);
        if (length > 0 && (size_t)length < sizeof(line) &&
            (fstat(trace_fd, &file) || file.st_dev != trace_identity.st_dev ||
             file.st_ino != trace_identity.st_ino ||
             write(trace_fd, line, (size_t)length) != length))
            trace_failed = 1;
    }
    errno = outgoing_errno;
    return rc;
}
