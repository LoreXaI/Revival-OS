/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lab-only timing of the existing GnuTLS in-place encryption API on Linux. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <time.h>
#include <unistd.h>

typedef int (*encrypt_fn)(void *, const void *, size_t, const struct iovec *,
                          int, const struct iovec *, int, void *, size_t *);
static encrypt_fn real_encrypt;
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
    if (!real_encrypt)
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
    char line[160];
    int length;
    struct stat file;

    if (trace_fd < 0 || trace_failed)
        return real_encrypt(handle, nonce, nonce_len, auth, auth_count,
                            iov, count, tag, tag_size);
    for (int i = 0; iov && i < count; i++)
        bytes += iov[i].iov_len;

    start = now_ns(CLOCK_MONOTONIC);
    cpu_start = now_ns(CLOCK_THREAD_CPUTIME_ID);
    errno = incoming_errno;
    rc = real_encrypt(handle, nonce, nonce_len, auth, auth_count, iov, count,
                      tag, tag_size);
    outgoing_errno = errno;
    cpu_finish = now_ns(CLOCK_THREAD_CPUTIME_ID);
    finish = now_ns(CLOCK_MONOTONIC);
    if (start && finish >= start && cpu_start && cpu_finish >= cpu_start) {
        length = snprintf(line, sizeof(line),
                          "%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%d,%d\n",
                          start, finish, cpu_finish - cpu_start, bytes, count, rc);
        if (length > 0 && (size_t)length < sizeof(line) &&
            (fstat(trace_fd, &file) || file.st_dev != trace_identity.st_dev ||
             file.st_ino != trace_identity.st_ino ||
             write(trace_fd, line, (size_t)length) != length))
            trace_failed = 1;
    }
    errno = outgoing_errno;
    return rc;
}
