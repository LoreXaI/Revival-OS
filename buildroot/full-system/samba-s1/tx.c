/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Synchronous TX adaptation of cesa/src/ccm-batch-fixture.c, using the
 * historical skcipher contract. Exactly one MAC pass then one stream pass.
 * Adapted from backend-close/native/tx.c at 138d4fc. */
#define _GNU_SOURCE
#include "tx.h"
#include <linux/if_alg.h>
#ifdef OFFLINE_CHECKS
#include <nettle/cbc.h>
#endif
#include <pthread.h>
#include <nettle/memxor.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#include "format.h"

struct workspace {
    uint8_t chain[BLOCK], tag[BLOCK];
    uint8_t blocks[];
};

/* A Samba worker performs a synchronous transform. Serialize TX in each
 * process while private buffers and socket descriptors are live. A normal
 * fork from a different thread waits for that interval to end. Caller must
 * never fork reentrantly (including from a signal handler) in this interval.
 * No Samba callbacks or GnuTLS fallback are made under this lock. */
static pthread_mutex_t guard = PTHREAD_MUTEX_INITIALIZER;
static bool fork_ready;

static void acquire(void)
{
    if (pthread_mutex_lock(&guard))
        _exit(70);
}

static void release(void)
{
    if (pthread_mutex_unlock(&guard))
        _exit(70);
}

static void __attribute__((constructor)) protect_fork(void)
{
    fork_ready = !pthread_atfork(acquire, release, release);
}

static size_t workspace_bytes(const struct tx *t)
{
    return sizeof(struct workspace) + t->batch;
}

struct cipher_pair {
    int cbc, ecb;
    int cbc_op, ecb_op;
#ifdef OFFLINE_CHECKS
    struct aes128_ctx fixture;
#endif
};

#ifdef OFFLINE_CHECKS
struct faults {
    bool no_memory;
    size_t fail_accept, short_send, short_receive;    /* 1-based operation number */
    void (*after)(struct tx *, size_t);
    void (*before_tag)(struct tx *);
    void *arg;
};

bool tx_cancel(struct tx *t)
{
    int expected = PENDING;
    return atomic_compare_exchange_strong(&t->gate, &expected, CANCELLED);
}

#endif

/* No secret-dependent driver choices, generic names or implicit fallback. */
static int keyed_socket(struct counters *s, const char *driver, const uint8_t *key)
{
    struct sockaddr_alg a = {.salg_family = AF_ALG, .salg_type = "skcipher"};
    size_t n = strlen(driver);
    if (n >= sizeof(a.salg_name))
        return -1;
    memcpy(a.salg_name, driver, n + 1);
    ++s->setup;
    int fd = socket(AF_ALG, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return -1;
    ++s->setup;
    if (!bind(fd, (const struct sockaddr *)&a, sizeof(a))) {
        ++s->setup;
        if (!setsockopt(fd, SOL_ALG, ALG_SET_KEY, key, BLOCK))
            return fd;
    }
    ++s->closes;
    close(fd);
    return -1;
}

static bool start(struct tx *t, struct cipher_pair *p, const uint8_t *key)
{
    p->cbc_op = p->ecb_op = -1;
#ifdef OFFLINE_CHECKS
    if (t->provider == NETTLE_FIXTURE) {
        aes128_set_encrypt_key(&p->fixture, key);
        return true;
    }
    if (t->provider != HOST_AESNI && t->provider != MARVELL_CESA)
        return false;
    bool mv = t->provider == MARVELL_CESA;
    const char *ecb = mv ? "mv-ecb-aes" : "ecb-aes-aesni";
    const char *cbc = mv ? "mv-cbc-aes" : "cbc-aes-aesni";
#else
    const char *ecb = "mv-ecb-aes", *cbc = "mv-cbc-aes";
#endif
    p->ecb = keyed_socket(&t->stats, ecb, key);
    if (p->ecb >= 0)
        p->cbc = keyed_socket(&t->stats, cbc, key);
    return p->cbc >= 0;
}

/* Close once, including on failure. Never retry a possibly reused FD. */
static bool end_phase(struct tx *t, int *slot)
{
    int fd = *slot;
    if (fd < 0)
        return true;
    *slot = -1;
    ++t->stats.closes;
    return close(fd) == 0;
}

static bool finish(struct tx *t, struct cipher_pair *p)
{
    int err = !end_phase(t, &p->cbc_op);
    err |= !end_phase(t, &p->ecb_op);
    if (p->ecb >= 0) {
        ++t->stats.closes;
        err |= close(p->ecb);
    }
    if (p->cbc >= 0) {
        ++t->stats.closes;
        err |= close(p->cbc);
    }
    explicit_bzero(p, sizeof(*p));
    return !err;
}

/* One child per pass, only within the current synchronous message.
 * Supply the CBC IV explicitly on every lot, including the initial zero IV.
 * No MSG_MORE, output published by the transport only into private scratch. */
static bool afalg(struct tx *t, struct cipher_pair *p, const uint8_t *input, uint8_t *blocks, size_t bytes,
                  const uint8_t *iv, size_t tx_size, size_t rx_size)
{
    enum { IV_DATA = sizeof(struct af_alg_iv) + BLOCK };
    union {
        struct cmsghdr align;
        uint8_t bytes[CMSG_SPACE(sizeof(uint32_t)) + CMSG_SPACE(IV_DATA)];
    } control = {0};
    struct iovec data = {(void *)input, tx_size}; /* sendmsg only, never recv */
    struct msghdr request = {
        .msg_iov = &data, .msg_iovlen = 1, .msg_control = control.bytes,
        .msg_controllen = CMSG_SPACE(sizeof(uint32_t)) + (iv ? CMSG_SPACE(IV_DATA) : 0),
    };
    struct cmsghdr *h = CMSG_FIRSTHDR(&request);
    if (!h)
        return false;
    h->cmsg_level = SOL_ALG;
    h->cmsg_type = ALG_SET_OP;
    h->cmsg_len = CMSG_LEN(sizeof(uint32_t));
    uint32_t op = ALG_OP_ENCRYPT;
    memcpy(CMSG_DATA(h), &op, sizeof(op));
    if (iv) {
        h = CMSG_NXTHDR(&request, h);
        if (!h)
            return false;
        h->cmsg_level = SOL_ALG;
        h->cmsg_type = ALG_SET_IV;
        h->cmsg_len = CMSG_LEN(IV_DATA);
        uint32_t size = BLOCK;
        memcpy(CMSG_DATA(h), &size, sizeof(size));
        memcpy(CMSG_DATA(h) + sizeof(size), iv, BLOCK);
    }
    int *slot = iv ? &p->cbc_op : &p->ecb_op;
    if (*slot < 0) {
        int fd = iv ? p->cbc : p->ecb;
        ++t->stats.accepts;
#ifdef OFFLINE_CHECKS
        if (t->test && t->test->fail_accept == t->stats.accepts)
            fd = -1;
#endif
        *slot = accept4(fd, NULL, NULL, SOCK_CLOEXEC);
    }
    int sock = *slot;
    bool ok = false;
    if (sock >= 0) {
        ++t->stats.sends;
        if (sendmsg(sock, &request, MSG_DONTWAIT | MSG_NOSIGNAL) == (ssize_t)bytes) {
            ++t->stats.receives;
            ok = recv(sock, blocks, rx_size, MSG_WAITALL) == (ssize_t)bytes;
        }
    }
    explicit_bzero(&control, sizeof(control));
    return ok;
}

static bool encrypt_blocks(struct tx *t, struct cipher_pair *p,
                           struct workspace *w, const uint8_t *input, size_t n, bool cbc)
{
    if (!n || n % BLOCK || n > t->batch || atomic_load(&t->gate) != PENDING)
        return false;
    struct counters *s = &t->stats;
    size_t tx_size = n, rx_size = n;
#ifdef OFFLINE_CHECKS
    size_t op = 1 + s->cbc + s->ecb;
    /* Deliberately shorten the iovec or receive capacity on selected lots.
     * This exercises mismatch handling, not a spontaneous kernel fault. */
    if (t->test && t->test->short_send == op)
        tx_size -= BLOCK;
    if (t->test && t->test->short_receive == op)
        rx_size -= BLOCK;
    if (t->provider == NETTLE_FIXTURE) {
        if (tx_size != n)
            return false;
        if (cbc) {
            uint8_t iv[BLOCK];
            memcpy(iv, w->chain, BLOCK);
            cbc_aes128_encrypt(&p->fixture, iv, rx_size, w->blocks, input);
            explicit_bzero(iv, sizeof(iv));
        } else {
            aes128_encrypt(&p->fixture, rx_size, w->blocks, w->blocks);
        }
        if (rx_size != n)
            return false;
    } else
#endif
    if (!afalg(t, p, input, w->blocks, n, cbc ? w->chain : NULL,
                      tx_size, rx_size))
        return false;
    if (cbc) {
        if (!s->cbc)
            s->first_cbc = n;
        s->last_cbc = n;
        ++s->cbc;
        s->cbc_bytes += n;
        memcpy(w->chain, w->blocks + n - BLOCK, BLOCK);
    } else {
        if (!s->ecb)
            s->first_ecb = n;
        s->last_ecb = n;
        ++s->ecb;
        s->ecb_bytes += n;
    }
    if (s->largest < n)
        s->largest = n;
#ifdef OFFLINE_CHECKS
    if (t->test && t->test->after)
        t->test->after(t, op);
#endif
    return atomic_load(&t->gate) == PENDING;
}

/* Exact vector sum prevalidated. First pass gathers only the current CBC
 * lot. Second pass consumes generated stream bytes directly in-place. */
struct cursor { size_t i, offset; };

static void visit(struct tx *t, struct cursor *c, uint8_t *b, size_t n, bool gather)
{
    while (n) {
        const struct iovec *v = &t->v[c->i];
        size_t k = v->iov_len - c->offset;
        if (k > n)
            k = n;
        uint8_t *data = (uint8_t *)v->iov_base + c->offset;
        if (gather) {
            memcpy(b, data, k);
            t->stats.gathered += k;
        } else {
            memxor(data, b, k);
            t->stats.xored += k;
        }
        b += k;
        n -= k;
        c->offset += k;
        if (c->offset == v->iov_len) {
            ++c->i;
            c->offset = 0;
        }
    }
}

static bool ccm_mac(struct tx *t, struct cipher_pair *p, struct workspace *w,
                    const uint8_t *nonce, const uint8_t *aad)
{
    struct cursor c = {0};
    prefix(w->blocks, nonce, aad, t->length);
    size_t used = PREFIX, left = t->length;
    do {
        size_t n = left < t->batch - used ? left : t->batch - used;
        /* Disjoint vectors, held exclusively by the caller until return.
         * Borrow only a whole payload span through the synchronous send.
         * Keep prefix, padding and all output private. */
        const uint8_t *input = w->blocks;
        if (!used && n % BLOCK == 0 && t->length > 131072 && t->count == 3 &&
            c.i == 2 && c.offset < t->v[2].iov_len && n <= t->v[2].iov_len - c.offset) {
            input = (const uint8_t *)t->v[2].iov_base + c.offset;
            c.offset += n;
            if (c.offset == t->v[2].iov_len) {
                ++c.i;
                c.offset = 0;
            }
        } else {
            visit(t, &c, w->blocks + used, n, true);
        }
        used += n;
        /* The prefix and every non-final lot are whole blocks. */
        memset(w->blocks + used, 0, block_round(used) - used);
        if (!encrypt_blocks(t, p, w, input, block_round(used), true))
            return false;
        used = 0;
        left -= n;
    } while (left);
    /* A failed close aborts before any in-place work. */
    return end_phase(t, &p->cbc_op);
}

static bool ccm_stream(struct tx *t, struct cipher_pair *p, struct workspace *w,
                       const uint8_t *nonce)
{
    struct cursor c = {0};
    size_t first = 0, used = BLOCK, left = t->length;
    do {
        size_t n = left < t->batch - used ? left : t->batch - used;
        size_t bytes = used + block_round(n);
        counters(w->blocks, nonce, first, bytes);
        if (!encrypt_blocks(t, p, w, w->blocks, bytes, false))
            return false;
        if (!first)
            memxor3(w->tag, w->chain, w->blocks, BLOCK);
        visit(t, &c, w->blocks + used, n, false);
        first += bytes / BLOCK;
        used = 0;
        left -= n;
    } while (left);
    return true;
}

static bool disjoint(const void *p, size_t n, const void *q, size_t m)
{
    uintptr_t a = (uintptr_t)p, b = (uintptr_t)q;
    return a && b && n <= UINTPTR_MAX - a && m <= UINTPTR_MAX - b &&
           (a + n <= b || b + m <= a);
}

static bool valid(const struct tx *t, const uint8_t *key)
{
    if (t->count > 3 || !t->count || t->length > LIMIT || !key)
        return false;
    if (t->tag && (!disjoint(t->tag, BLOCK, t, sizeof(*t)) ||
                   !disjoint(t->tag, BLOCK, key, BLOCK)))
        return false;
    size_t left = t->length;
    for (size_t i = 0; i < t->count; ++i) {
        const struct iovec *v = &t->v[i];
        if (!v->iov_len || v->iov_len > left ||
            !disjoint(v->iov_base, v->iov_len, t, sizeof(*t)) ||
            (t->tag && !disjoint(v->iov_base, v->iov_len, t->tag, BLOCK)) ||
            !disjoint(v->iov_base, v->iov_len, key, BLOCK))
            return false;
        for (size_t j = 0; j < i; ++j)
            if (!disjoint(v->iov_base, v->iov_len, t->v[j].iov_base, t->v[j].iov_len))
                return false;
        left -= v->iov_len;
    }
    return !left;
}

/* Commit arbitrates cancellation only. The caller must wait for RETURN
 * (or join) even after a successful cancellation or commit. */
static enum outcome resolve(struct tx *t, enum outcome result, struct workspace *w)
{
    int expected = PENDING;
    if (!atomic_compare_exchange_strong(&t->gate, &expected, DECIDED))
        result = DISCARD;
    if (result == SEALED) {
#ifdef OFFLINE_CHECKS
        if (t->test && t->test->before_tag)
            t->test->before_tag(t);
#endif
        memcpy(t->tf + 4, w->tag, BLOCK);
        if (t->tag)
            memcpy(t->tag, w->tag, BLOCK);
    }
    if (result == DISCARD && w) {
        for (size_t i = 0; i < t->count; ++i)
            explicit_bzero(t->v[i].iov_base, t->v[i].iov_len);
    }
    if (w) {
        explicit_bzero(w, workspace_bytes(t));
        t->stats.wipe = workspace_bytes(t);
        free(w);
    }
    if (result == SEALED)
        atomic_store_explicit(&t->gate, PUBLISHED, memory_order_release);
    return result;
}

/* Before the first lot only, decline on unavailable resources. Once started,
 * fail closed even if the input happens to be intact. No partial retry. */
static enum outcome seal(struct tx *t, const uint8_t *key, const uint8_t *nonce,
                         const uint8_t *aad)
{
    if (atomic_load(&t->gate) != PENDING)
        return DISCARD;
    if (t->batch != BATCH)
        return resolve(t, DECLINE, NULL);
#ifdef OFFLINE_CHECKS
    if (t->test && t->test->no_memory)
        return resolve(t, DECLINE, NULL);
#endif
    struct workspace *w = malloc(workspace_bytes(t));
    if (!w)
        return resolve(t, DECLINE, NULL);
    memset(w->chain, 0, BLOCK);
    struct cipher_pair p = {.cbc = -1, .ecb = -1};
    enum outcome result = DECLINE;
    if (start(t, &p, key)) {
        if (ccm_mac(t, &p, w, nonce, aad) && ccm_stream(t, &p, w, nonce))
            result = SEALED;
        /* A failed first accept only gathered plaintext into scratch.
         * Every attempted sendmsg, even a short one, rules out fallback. */
        else if (t->stats.accepts == 1 && t->stats.sends == 0)
            result = DECLINE;
        else
            result = DISCARD;
    }
    if (!finish(t, &p))
        result = DISCARD;
    return resolve(t, result, w);
}

static uint32_t le32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

/* Mirror the large single successful READ filter in the private TX replay.
 * Caller must establish algorithm, scope, handle, key and policy separately.
 * All other forms, including the existing small-message path, stay stock. */
enum outcome tx_read(struct tx *t, const uint8_t key[BLOCK])
{
    const uint8_t *h = t->v[0].iov_base, *b = t->v[1].iov_base;
    if (t->count != 3 || t->length <= 131072 || !valid(t, key) ||
        memcmp(t->tf, "\xfdSMB", 4) || le32(t->tf + 36) != t->length ||
        t->v[0].iov_len != 64 || memcmp(h, "\xfeSMB", 4) ||
        h[4] != 64 || h[5] || le32(h + 8) || h[12] != 8 || h[13] ||
        !(h[16] & 1) || le32(h + 20) ||
        t->v[1].iov_len != 16 || b[0] != 17 || b[1] || b[2] != 80 ||
        le32(b + 4) != t->v[2].iov_len || !fork_ready)
        return resolve(t, DECLINE, NULL);
    int previous;
    if (pthread_setcancelstate(PTHREAD_CANCEL_DISABLE, &previous))
        return resolve(t, DECLINE, NULL);
    acquire();
    enum outcome result = seal(t, key, t->tf + 20, t->tf + 20);
    release();
    if (pthread_setcancelstate(previous, NULL))
        _exit(70);
    return result;
}
