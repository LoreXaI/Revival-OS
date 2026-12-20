/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Private DT_NEEDED of the S1 daemon only. No receive, signing, key-init or nonce hooks. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <nettle/version.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include <string.h>
#include "abi.h"
#include "tx.h"

struct scope {
    struct smb2_signing_key *key;
    struct iovec *vector;
    int count;
};
static _Thread_local const struct scope *active;
static __typeof__(&smb2_signing_encrypt_pdu) samba_tx;
static __typeof__(&gnutls_aead_cipher_encryptv2) gnutls_tx;
static bool enabled;
static int fd = -1;
static struct stat identity;


static void __attribute__((constructor)) configure(void)
{
    samba_tx = dlvsym(RTLD_NEXT, "smb2_signing_encrypt_pdu",
                      "SAMBA_4.22.11_PRIVATE_SAMBA");
    gnutls_tx = dlvsym(RTLD_NEXT, "gnutls_aead_cipher_encryptv2", "GNUTLS_3_6_10");
    if (!gnutls_tx || !samba_tx)
        _exit(70);
    const char *profile = secure_getenv("REVIVAL_CCM_LAB");
    enabled = profile && !strcmp(profile, "afalg") &&
              !strcmp(gnutls_check_version(NULL), "3.8.13") &&
              nettle_version_major() == 3 && nettle_version_minor() == 10;
    const char *trace = secure_getenv("REVIVAL_SMB_S1_TRACE");
    if (!trace || strcmp(trace, "1"))
        return;
    fd = open("/run/revival-smb/s1.csv",
              O_WRONLY | O_APPEND | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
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
    if (!enabled)
        return samba_tx(key, v, count);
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
    if (!active || !active->vector || active->count != 4 || vc != 3 || v != active->vector + 1)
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
    uintptr_t a = (uintptr_t)p, b = (uintptr_t)tag;
    if (a > UINTPTR_MAX - 52 || b > UINTPTR_MAX - 16 ||
        (tag != p + 4 && a < b + 16 && b < a + 52))
        return "overlap";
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

#ifdef OFFLINE_CHECKS
enum outcome fixture_run(struct tx *, const uint8_t *);
#endif

/* Diagnostic run only. A single append per result, without payload,
 * identifiers, key, nonce or tag. Reconcile with independent wire counts. */
static void record(const char *route, size_t n, int rc, const struct counters *s)
{
    char line[256];
    struct stat st;
    int len = snprintf(line, sizeof(line),
                       "%s,%zu,%d,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu\n",
                       route, n, rc, s->cbc, s->ecb, s->cbc_bytes, s->ecb_bytes,
                       s->largest, s->gathered, s->xored, s->wipe);
    if (len <= 0 || (size_t)len >= sizeof(line) || fstat(fd, &st) ||
        st.st_ino != identity.st_ino || st.st_dev != identity.st_dev ||
        write(fd, line, len) != len)
        _exit(73);
}

int gnutls_aead_cipher_encryptv2(gnutls_aead_cipher_hd_t h, const void *nonce,
                                 size_t nl, const giovec_t *auth, int ac,
                                 const giovec_t *v, int vc, void *tag, size_t *tl)
{
    if (!active)
        return gnutls_tx(h, nonce, nl, auth, ac, v, vc, tag, tl);
    int in = errno;
    const char *route = eligible(h, nonce, nl, auth, ac, v, vc, tag, tl);
    size_t n = 0;
    if (v && vc > 0) {
        for (int i = 0; i < vc; ++i) {
            if (v[i].iov_len > SIZE_MAX - n) {
                route = "overflow";
                n = 0;
                break;
            }
            n += v[i].iov_len;
        }
    }
    struct tx t = {.batch = BATCH, .length = n, .count = 3, .tag = tag};
    atomic_init(&t.gate, PENDING);
    int rc = GNUTLS_E_ENCRYPTION_FAILED;
    bool delegate = route != NULL;
    if (!delegate) {
        memcpy(t.v, v, sizeof(t.v));
        memcpy(t.tf, active->vector[0].iov_base, sizeof(t.tf));
#ifdef OFFLINE_CHECKS
        enum outcome answer = fixture_run(&t, active->key->blob.data);
#else
        enum outcome answer = tx_read(&t, active->key->blob.data);
#endif
        if (answer == DECLINE) {
            /* Only allowed before any operation, with all vectors intact. */
            route = "decline";
            delegate = true;
        } else if (answer == SEALED && atomic_load(&t.gate) == PUBLISHED) {
#ifdef OFFLINE_CHECKS
            route = "fixture";
#else
            route = "marvell";
#endif
            rc = 0;
        } else {
            /* tx_read has withdrawn modified buffers. Never retry this PDU. */
            route = "discard";
        }
    }
    errno = in;
    if (delegate)
        rc = gnutls_tx(h, nonce, nl, auth, ac, v, vc, tag, tl);
    int out = errno;
    if (fd >= 0)
        record(route, n, rc, &t.stats);
    explicit_bzero(&t, sizeof(t));
    errno = out;
    return rc;
}
