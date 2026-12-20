/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Standalone, one synthetic message per process. Never link to the server.
 * Observe the literal driver names and budgets on the first operation of
 * each keyed fd. Never request another provider or adjust any socket. */
#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <linux/if_alg.h>
#include <nettle/ccm.h>
#include <nettle/sha2.h>
#include <nettle/version.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

struct observation {
    const char *name;
    int fd, snd, rcv;
};
static struct observation drivers[2];
static int budget_calls, budget_error, bind_error;
static size_t early_closes;
static size_t required;

static int observed_bind(int fd, const struct sockaddr *a, socklen_t len)
{
    const struct sockaddr_alg *alg = (const struct sockaddr_alg *)a;
    if (len == sizeof(*alg) && a->sa_family == AF_ALG) {
        for (int i = 0; i < 2; ++i) {
            if (drivers[i].name && !strcmp((const char *)alg->salg_name, drivers[i].name)) {
                if (bind(fd, a, len))
                    bind_error = errno;
                else {
                    drivers[i].fd = fd;
                    return 0;
                }
                return -1;
            }
        }
    }
    bind_error = EINVAL;
    return -1;
}

static bool value(int fd, int option, int *n)
{
    socklen_t len = sizeof(*n);
    ++budget_calls;
    if (getsockopt(fd, SOL_SOCKET, option, n, &len)) {
        budget_error = errno;
        return false;
    }
    if (len != sizeof(*n) || *n <= 0 || (size_t)*n < required) {
        budget_error = ENOBUFS;
        return false;
    }
    return true;
}

static int observed_accept(int fd, struct sockaddr *a, socklen_t *len, int flags)
{
    int op = accept4(fd, a, len, flags);
    if (op < 0)
        return op;
    for (int i = 0; i < 2; ++i) {
        struct observation *d = drivers + i;
        if (d->fd == fd) {
            if ((d->snd && d->rcv) ||
                (value(op, SO_SNDBUF, &d->snd) && value(op, SO_RCVBUF, &d->rcv)))
                return op;
            break;
        }
    }
    if (!budget_error)
        budget_error = EINVAL;
    ++early_closes;
    close(op);
    return -1;
}

#define bind observed_bind
#define accept4 observed_accept
#include "tx.c"
#undef accept4
#undef bind

enum { SLICE = 4096 };
struct snapshot {
    uint64_t wall, cpu;
    struct rusage usage;
};

static uint64_t read_ns(clockid_t id)
{
    struct timespec ts;
    if (clock_gettime(id, &ts))
        return 0;
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static struct snapshot snap(void)
{
    struct snapshot s = {.wall = read_ns(CLOCK_MONOTONIC), .cpu = read_ns(CLOCK_THREAD_CPUTIME_ID)};
    if (!s.wall || !s.cpu || getrusage(RUSAGE_SELF, &s.usage)) {
        puts("{\"ok\":false,\"reason\":\"clock-or-rusage\"}");
        exit(1);
    }
    return s;
}

static uint64_t usec(struct timeval v)
{
    return (uint64_t)v.tv_sec * 1000000 + v.tv_usec;
}

static void put_le(uint8_t *p, size_t n)
{
    for (unsigned i = 0; i < 4; ++i)
        p[i] = n >> (i * 8);
}

/* Regeneration in 4 KiB aligned slices saves a second message-sized buffer. */
static void fill(uint8_t *dst, size_t pos, size_t n, size_t total)
{
    for (size_t i = 0; i < n; ++i)
        dst[i] = (pos+i) ^ ((pos+i) >> 11);
    if (!pos) {
        memset(dst, 0, 80);
        memcpy(dst, "\xfeSMB", 4);
        dst[4] = 64;
        dst[12] = 8;
        dst[16] = 1;
        dst[64] = 17;
        dst[66] = 80;
        put_le(dst + 68, total - 80);
    }
}

struct comparison { bool bytes, tag, digest; };

static struct comparison compare(const struct tx *t, const uint8_t *key,
                                 const uint8_t *nonce, const uint8_t *aad,
                                 const uint8_t *data, const uint8_t *kat)
{
    struct ccm_aes128_ctx c;
    struct sha256_ctx expected, measured;
    uint8_t x[SHA256_DIGEST_SIZE], y[SHA256_DIGEST_SIZE], tag[BLOCK], buf[SLICE];
    struct comparison r = {.bytes = true};
    ccm_aes128_set_key(&c, key);
    ccm_aes128_set_nonce(&c, NONCE, nonce, AAD, t->length, BLOCK);
    ccm_aes128_update(&c, AAD, aad);
    sha256_init(&expected);
    sha256_init(&measured);
    for (size_t pos = 0; pos < t->length; pos += SLICE) {
        size_t n = t->length - pos < SLICE ? t->length - pos : SLICE;
        if (kat)
            memcpy(buf, kat, n);
        else
            fill(buf, pos, n, t->length);
        ccm_aes128_encrypt(&c, n, buf, buf);
        sha256_update(&expected, n, buf);
        sha256_update(&measured, n, data + pos);
        if (memcmp(data + pos, buf, n))
            r.bytes = false;
    }
    ccm_aes128_digest(&c, BLOCK, tag);
    r.tag = !memcmp(t->tf + 4, tag, BLOCK);
    sha256_update(&expected, BLOCK, tag);
    sha256_update(&measured, BLOCK, t->tf + 4);
    sha256_digest(&expected, sizeof(x), x);
    sha256_digest(&measured, sizeof(y), y);
    r.digest = !memcmp(x, y, sizeof(x));
    explicit_bzero(&c, sizeof(c));
    explicit_bzero(buf, sizeof(buf));
    return r;
}

int main(int argc, char **argv)
{
    if (argc != 4 || nettle_version_major() != 3 || nettle_version_minor() != 10)
        return 2;
    required = !strcmp(argv[2], "32") ? 32768 : !strcmp(argv[2], "120") ? 122880 : 0;
    bool kat = !strcmp(argv[3], "kat");
    size_t n = kat ? 32 : !strcmp(argv[3], "edge") ? 131073 :
               !strcmp(argv[3], "full") ? LIMIT : 0;
    if (!required || !n)
        return 2;
    struct tx t = {.length = n, .batch = required, .count = kat ? 1 : 3};
    if (!strcmp(argv[1], "nettle"))
        t.provider = NETTLE_FIXTURE;
#ifdef __arm__
    else if (!strcmp(argv[1], "marvell")) {
        t.provider = MARVELL_CESA;
        drivers[0].name = "mv-cbc-aes";
        drivers[1].name = "mv-ecb-aes";
    }
#else
    else if (!strcmp(argv[1], "host-aesni")) {
        t.provider = HOST_AESNI;
        drivers[0].name = "cbc-aes-aesni";
        drivers[1].name = "ecb-aes-aesni";
    }
#endif
    else
        return 2;
    alarm(45);
    drivers[0].fd = drivers[1].fd = -1;
#include "vector.h"
    uint8_t *m = malloc(n);
    if (!m) {
        puts("{\"ok\":false,\"reason\":\"allocation\"}");
        return 1;
    }
    if (kat) {
        memcpy(m, kat_input, n);
        t.v[0] = (struct iovec){m, n};
    } else {
        memset(key, 0x31, sizeof(key));
        memset(nonce, 0, sizeof(nonce));
        put_le(nonce, n);
        put_le(nonce + 4, required);
        memset(aad, 0, AAD);
        memcpy(aad, nonce, NONCE);
        put_le(aad + 16, n);
        aad[22] = 1;
        aad[24] = 42;
        memcpy(t.tf, "\xfdSMB", 4);
        memcpy(t.tf + 20, aad, AAD);
        fill(m, 0, n, n);
        t.v[0] = (struct iovec){m, 64};
        t.v[1] = (struct iovec){m + 64, 16};
        t.v[2] = (struct iovec){m + 80, n - 80};
    }
    struct snapshot a = snap();
    errno = 0;
    enum outcome result = kat ? seal(&t, key, nonce, aad) : tx_read(&t, key);
    int last_error = errno;
    struct snapshot b = snap();
    bool sealed = result == SEALED && atomic_load(&t.gate) == PUBLISHED;
    const struct counters *s = &t.stats;
    size_t cbc = (block_round(n) + PREFIX + required - 1) / required;
    size_t ecb = (block_round(n) + BLOCK + required - 1) / required;
    bool linux_path = t.provider != NETTLE_FIXTURE;
    size_t lots = linux_path ? cbc + ecb : 0;
    bool transport = !budget_error && !bind_error &&
        s->setup == (linux_path ? 6u : 0u) && budget_calls == (linux_path ? 4 : 0) &&
        s->accepts == lots && s->sends == lots && s->receives == lots &&
        s->closes == (linux_path ? lots + 2 : 0);
    bool quantities = s->cbc == cbc && s->ecb == ecb && s->largest <= required &&
        s->cbc_bytes == block_round(n) + PREFIX && s->ecb_bytes == block_round(n) + BLOCK &&
        s->gathered == n && s->xored == n && s->wipe == required + 32;
    struct comparison r = {0};
    if (sealed) {
        r = compare(&t, key, nonce, aad, m, kat ? kat_input : NULL);
        if (kat) {
            r.bytes &= !memcmp(m, kat_sealed, n);
            r.tag &= !memcmp(t.tf + 4, kat_sealed + n, BLOCK);
        }
    }
    struct snapshot c = snap();
    bool ok = sealed && transport && quantities && r.bytes && r.tag && r.digest;
    const char *why = ok ? "verified" : bind_error ? "binding" : budget_error ? "budget" :
        result == DECLINE ? "preflight" : !sealed ? "transport-or-discard" :
        !transport || !quantities ? "counters" : "comparison";
    printf("{\"ok\":%s,\"reason\":\"%s\",\"requested\":\"%s\",\"stage\":\"%s\","
           "\"batch_B\":%zu,\"message_B\":%zu,\"bound_cbc\":\"%s\",\"bound_ecb\":\"%s\","
           "\"cbc_sndbuf\":%d,\"cbc_rcvbuf\":%d,\"ecb_sndbuf\":%d,\"ecb_rcvbuf\":%d,"
           "\"bind_errno\":%d,\"budget_errno\":%d,\"tx_errno\":%d,",
           ok ? "true" : "false", why, argv[1], argv[3], required, n,
           drivers[0].fd >= 0 ? drivers[0].name : "-", drivers[1].fd >= 0 ? drivers[1].name : "-",
           drivers[0].snd, drivers[0].rcv, drivers[1].snd, drivers[1].rcv,
           bind_error, budget_error, sealed ? 0 : last_error);
    printf("\"sealed\":%d,\"bytes_ok\":%d,\"tag_ok\":%d,\"sha256_ok\":%d,"
           "\"cbc\":%zu,\"ecb\":%zu,\"cbc_B\":%zu,\"ecb_B\":%zu,\"max_B\":%zu,"
           "\"first_cbc_B\":%zu,\"first_ecb_B\":%zu,\"last_cbc_B\":%zu,\"last_ecb_B\":%zu,"
           "\"setup\":%zu,\"budget_calls\":%d,\"accept\":%zu,\"send\":%zu,\"recv\":%zu,"
           "\"close\":%zu,\"heap_wipe_B\":%zu,\"gather_B\":%zu,\"inplace_B\":%zu,",
           sealed, r.bytes, r.tag, r.digest, s->cbc, s->ecb, s->cbc_bytes, s->ecb_bytes,
           s->largest, s->first_cbc, s->first_ecb, s->last_cbc, s->last_ecb,
           s->setup, budget_calls, s->accepts, s->sends, s->receives, s->closes + early_closes,
           s->wipe, s->gathered, s->xored);
    printf("\"tx_user_us\":%" PRIu64 ",\"tx_system_us\":%" PRIu64 ",",
           usec(b.usage.ru_utime)-usec(a.usage.ru_utime),
           usec(b.usage.ru_stime)-usec(a.usage.ru_stime));
    printf("\"start_ns\":%" PRIu64 ",\"end_ns\":%" PRIu64 ",\"wall_ns\":%" PRIu64
           ",\"thread_cpu_ns\":%" PRIu64 ",\"verify_wall_ns\":%" PRIu64
           ",\"verify_cpu_ns\":%" PRIu64 ",\"tx_minflt\":%ld,\"tx_majflt\":%ld,"
           "\"peak_pre_kib\":%ld,\"peak_post_kib\":%ld}\n",
           a.wall, b.wall, b.wall-a.wall, b.cpu-a.cpu, c.wall-b.wall, c.cpu-b.cpu,
           b.usage.ru_minflt-a.usage.ru_minflt, b.usage.ru_majflt-a.usage.ru_majflt,
           a.usage.ru_maxrss, b.usage.ru_maxrss);
    explicit_bzero(m, n);
    free(m);
    explicit_bzero(key, sizeof(key));
    return ok ? 0 : 1;
}
