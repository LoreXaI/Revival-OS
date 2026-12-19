/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Private r4 listener only. No receive, signing, key-init or nonce hooks. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <nettle/version.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "stream.h"

struct scope {
    struct smb2_signing_key *key;
    struct iovec *vector;
    int count;
};
static _Thread_local const struct scope *active;
static __typeof__(&smb2_signing_encrypt_pdu) samba_tx;
static __typeof__(&gnutls_aead_cipher_encryptv2) gnutls_tx;
static size_t limit;
static int gather_mode;
static int fd = -1;
static struct stat identity;
static _Thread_local int trace_failed;

static void __attribute__((constructor)) configure(void)
{
    const char *mode = secure_getenv("REVIVAL_SMB_TX");
    const char *path = secure_getenv("REVIVAL_SMB_TX_LOG");
    samba_tx = dlvsym(RTLD_NEXT, "smb2_signing_encrypt_pdu",
                      "SAMBA_4.22.11_PRIVATE_SAMBA");
    gnutls_tx = dlvsym(RTLD_NEXT, "gnutls_aead_cipher_encryptv2", "GNUTLS_3_6_10");
    if (!gnutls_tx)
        _exit(70);
    if (!samba_tx || !mode)
        return;
    if (strcmp(gnutls_check_version(NULL), "3.8.13") ||
        nettle_version_major() != 3 || nettle_version_minor() != 10)
        _exit(71);
    if (!strcmp(mode, "stream96")) limit = 96 * 1024;
    else if (!strcmp(mode, "stream128")) limit = 128 * 1024;
    else if (!strcmp(mode, "stream64")) limit = 64 * 1024;
    else if (!strcmp(mode, "stream32")) limit = 32 * 1024;
    else if (!strcmp(mode, "gather")) gather_mode = 1;
    else if (strcmp(mode, "stock")) _exit(72);
    if (!path)
        return;
    fd = open(path, O_WRONLY | O_APPEND | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0 || fstat(fd, &identity) || !S_ISREG(identity.st_mode) ||
        (identity.st_mode & 0777) != 0600 || identity.st_nlink != 1 ||
        identity.st_uid != geteuid())
        _exit(73);
}

/* Scope only the synchronous call. The original implementation validates
 * the key, initializes its handle, sets TF fields and places the final tag. */
NTSTATUS smb2_signing_encrypt_pdu(struct smb2_signing_key *key,
                                 struct iovec *v, int count)
{
    if (!samba_tx)
        _exit(74);
    const struct scope here = {key, v, count};
    const struct scope *outer = active;
    active = &here;
    NTSTATUS status = samba_tx(key, v, count);
    active = outer;
    return status;
}

static uint32_t le32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static const char *eligible(gnutls_aead_cipher_hd_t h, const void *nonce,
                            size_t nl, const giovec_t *auth, int ac,
                            const giovec_t *v, int vc, void *tag, size_t *tl)
{
    if (!active || active->count != 4 || vc != 3 || v != active->vector + 1)
        return "shape";
    const struct smb2_signing_key *k = active->key;
    if (!k || !k->blob.data || k->blob.length != 16 || k->cipher_algo_id != 1 ||
        !h || h != k->cipher_hnd || gnutls_fips140_mode_enabled())
        return "cipher";
    const struct iovec *tf = active->vector;
    const uint8_t *p = tf->iov_base;
    if (!p || tf->iov_len != 52 || memcmp(p, "\xfdSMB", 4) ||
        nonce != p + 20 || nl != 11 || !auth || ac != 1 ||
        auth->iov_base != nonce || auth->iov_len != 32 || !tag || !tl || *tl != 16)
        return "transform";
    const uint8_t *head = v[0].iov_base, *body = v[1].iov_base;
    size_t n = v[2].iov_len;
    if (!head || v[0].iov_len != 64 || memcmp(head, "\xfeSMB", 4) ||
        head[4] != 64 || head[5] || le32(head+8) || head[12] != 8 || head[13] ||
        !(head[16] & 1) || le32(head+20))
        return "control";
    if (!body || v[1].iov_len != 16 || body[0] != 17 || body[1] || body[2] != 80 ||
        !v[2].iov_base || n > 8388608 || n != le32(body+4) || n+80 != le32(p+36))
        return "layout";
    if (n + 80 <= 131072)
        return "small";
    for (int i = 0; i < 4; ++i) {
        uintptr_t a = (uintptr_t)tf[i].iov_base;
        if (a > UINTPTR_MAX - tf[i].iov_len)
            return "overlap";
        for (int j = 0; j < i; ++j) {
            uintptr_t b = (uintptr_t)tf[j].iov_base;
            if (a < b + tf[j].iov_len && b < a + tf[i].iov_len)
                return "overlap";
        }
    }
    return NULL;
}

struct stamp { uint64_t wall, cpu; };

static uint64_t ns(clockid_t clock)
{
    struct timespec t;
    if (clock_gettime(clock, &t))
        return 0;
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static struct stamp stamp(void)
{
    if (fd < 0)
        return (struct stamp){0};
    return (struct stamp){ns(CLOCK_MONOTONIC), ns(CLOCK_THREAD_CPUTIME_ID)};
}

/* Measurement control reproducing the trailing-tag CCM branch of GnuTLS
 * 3.8.13 encryptv2_fallback, including its realloc growth and provider. */
static int gather(gnutls_aead_cipher_hd_t h, const uint8_t *nonce,
                  const giovec_t *v, size_t n, uint8_t *tag,
                  struct metrics *m, struct stamp *t)
{
    int rc = GNUTLS_E_MEMORY_ERROR;
    uint8_t *aad = gnutls_realloc(NULL, 32), *buf = NULL;
    if (!aad)
        goto done;
    ++m->allocations;
    memcpy(aad, nonce, 32);
    buf = gnutls_realloc(NULL, n);
    if (!buf)
        goto done;
    ++m->allocations;
    for (int i = 0; i < 3; ++i) {
        memcpy(buf + m->copies, v[i].iov_base, v[i].iov_len);
        m->copies += v[i].iov_len;
    }
    size_t len = n + 16;
    uint8_t *grown = gnutls_realloc(buf, len);
    if (!grown)
        goto done;
    buf = grown;
    ++m->allocations;
    m->peak = len + 32;
    t[1] = stamp();
    ++m->calls;
    rc = gnutls_aead_cipher_encrypt(h, nonce, 11, aad, 32, 16, buf, n, buf, &len);
    t[2] = stamp();
    if (rc < 0)
        goto done;
    if (len != n + 16) {
        rc = GNUTLS_E_ENCRYPTION_FAILED;
        goto done;
    }
    for (int i = 0; i < 3; ++i) {
        memcpy(v[i].iov_base, buf + (m->copies - n), v[i].iov_len);
        m->copies += v[i].iov_len;
    }
    memcpy(tag, buf+n, 16);
done:
    gnutls_free(buf);
    gnutls_free(aad);
    return rc;
}

static void record(const char *route, size_t n, int rc,
                   const struct metrics *m, const struct stamp *t)
{
    char line[384];
    struct stat s;
    int len = snprintf(line, sizeof(line),
                       "%s,%zu,%zu,%d,%zu,%zu,%zu,%zu,%zu,"
                       "%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ","
                       "%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                       route, limit, n, rc, m->copies, m->allocations, m->peak,
                       m->batches, m->calls, t[0].wall,
                       t[1].wall-t[0].wall, t[2].wall-t[1].wall, t[3].wall-t[2].wall,
                       t[1].cpu-t[0].cpu, t[2].cpu-t[1].cpu, t[3].cpu-t[2].cpu);
    if (len <= 0 || (size_t)len >= sizeof(line) || fstat(fd, &s) ||
        identity.st_ino != s.st_ino || identity.st_dev != s.st_dev ||
        write(fd, line, len) != len)
        trace_failed = 1;
}

int gnutls_aead_cipher_encryptv2(gnutls_aead_cipher_hd_t h, const void *nonce,
                                 size_t nl, const giovec_t *auth, int ac,
                                 const giovec_t *v, int vc, void *tag, size_t *tl)
{
    if (!active)
        return gnutls_tx(h, nonce, nl, auth, ac, v, vc, tag, tl);
    struct metrics m = {0};
    struct stamp t[4] = {0};
    size_t n = 0;
    int rc, in = errno;
    const char *route = eligible(h, nonce, nl, auth, ac, v, vc, tag, tl);
    for (int i = 0; i < vc; ++i)
        n += v[i].iov_len;

    t[0] = t[1] = stamp();
    errno = in;
    if (route || (!limit && !gather_mode)) {
        if (!route)
            route = "stock";
        rc = gnutls_tx(h, nonce, nl, auth, ac, v, vc, tag, tl);
    } else if (gather_mode) {
        route = "gather";
        rc = gather(h, nonce, v, n, tag, &m, t);
    } else {
        route = "stream";
        rc = stream(active->key->blob.data, nonce, auth->iov_base, v, vc, n,
                    limit, tag, &m);
    }
    int out = errno;
    if (fd >= 0 && !trace_failed) {
        t[3] = stamp();
        if (!t[2].wall)
            t[2] = t[3];
        record(route, n, rc, &m, t);
    }
    errno = out;
    return rc;
}
