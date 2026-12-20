/* SPDX-License-Identifier: GPL-3.0-or-later */
/* One synthetic READ. Never linked into smbd. Separate oracle after timed TX. */
#include "observe.h"
#include <malloc.h>
#include "tx.h"

#if defined(OFFLINE_CHECKS)
#error "No fixture backend in timed TX"
#elif defined(HOST_ONLY)
#define DRIVER_CBC "cbc-aes-aesni"
#define DRIVER_ECB "ecb-aes-aesni"
#else
#define DRIVER_CBC "mv-cbc-aes"
#define DRIVER_ECB "mv-ecb-aes"
#endif

static enum { STOCK, ALIGN32, DIRECT } variant;
static size_t offset_B, usable, blocks_mod64;
static uint64_t alloc_start, alloc_end, free_start, free_end;

static void *allocate_workspace(size_t size)
{
    void *p = NULL;
    alloc_start = read_ns(CLOCK_MONOTONIC);
    if (variant == ALIGN32) {
        if (posix_memalign(&p, 32, size))
            return NULL;
    } else {
        p = malloc(size);
    }
    alloc_end = read_ns(CLOCK_MONOTONIC);
    if (p) {
        usable = malloc_usable_size(p);
        blocks_mod64 = ((uintptr_t)p + 32) % 64;
    }
    return p;
}

static void release_workspace(void *p)
{
    free_start = read_ns(CLOCK_MONOTONIC);
    free(p);
    free_end = read_ns(CLOCK_MONOTONIC);
}

#define bind observed_bind
#define accept4 observed_accept
#include "tx.c"
#undef accept4
#undef bind
#include "fixture.h"
_Static_assert(sizeof(struct workspace) == 32, "workspace offset");

int main(int argc, char **argv)
{
    CHECK(argc == 4);
    if (!strcmp(argv[1], "align32")) variant = ALIGN32;
    else if (!strcmp(argv[1], "direct")) variant = DIRECT;
    else CHECK(!strcmp(argv[1], "stock"));
    size_t bytes;
    if (!strcmp(argv[2], "full")) bytes = 8388608;
    else if (!strcmp(argv[2], "residue")) bytes = 1048576;
    else if (!strcmp(argv[2], "edge")) bytes = 130993;
    else if (!strcmp(argv[2], "padded")) bytes = 245617;
    else return 2;
    CHECK(argv[3][0] && strlen(argv[3]) <= 2 && strspn(argv[3], "0123456789") == strlen(argv[3]));
    offset_B = strtoul(argv[3], NULL, 10);
    CHECK(offset_B < 64);
#ifndef HOST_ONLY
    CHECK(nettle_version_major() == 3 && nettle_version_minor() == 10);
#endif
    required = BATCH;
    drivers[0].name = DRIVER_CBC;
    drivers[1].name = DRIVER_ECB;
    drivers[0].fd = drivers[1].fd = -1;
    struct fixture f;
    size_t n = bytes + 80;
    init(&f, n, 73);
    struct tx *t = &f.tx;
    CHECK(valid(t, f.key) && (uintptr_t)t->v[2].iov_base % 64 == offset_B);
    struct mallinfo2 m0 = mallinfo2();
    struct snapshot a = snap();
    enum outcome status = tx_read(t, f.key);
    struct snapshot b = snap();
    struct mallinfo2 m1 = mallinfo2();
    CHECK(status == SEALED && atomic_load(&t->gate) == PUBLISHED);
    CHECK(!early_closes && !bind_error && !budget_error && budget_calls == 4);
    CHECK(alloc_start >= a.wall && alloc_start <= alloc_end && alloc_end < free_start &&
          free_start <= free_end && free_end <= b.wall && b.cpu >= a.cpu);
    CHECK(usable >= BATCH + 32 && (variant != ALIGN32 || blocks_mod64 % 32 == 0));
    const struct counters *s = &t->stats;
    size_t cb = block_round(n)+64, eb = block_round(n)+16;
    size_t ops = (cb+BATCH-1)/BATCH + (eb+BATCH-1)/BATCH;
    size_t saved = 0;
    if (variant == DIRECT)
        saved = (n % BLOCK ? (n + PREFIX) / BATCH * BATCH : n + PREFIX) - BATCH;
    CHECK(s->setup == 6 && s->accepts == ops && s->sends == ops && s->receives == ops &&
          s->closes == ops+2 && s->cbc_bytes == cb && s->ecb_bytes == eb && s->largest == BATCH &&
          s->gathered == n-saved && s->xored == n && s->wipe == BATCH+32);
    struct snapshot v0 = snap();
    oracle(&f, false);
    struct snapshot v1 = snap();
    CHECK(v1.wall > v0.wall && v1.cpu >= v0.cpu);

    printf("{\"schema\":\"mem02-s1-net-v1\",\"verified\":true,\"variant\":\"%s\",\"stage\":\"%s\","
           "\"driver_cbc\":\"%s\",\"driver_ecb\":\"%s\",\"payload_B\":%zu,"
           "\"payload_mod64\":%zu,\"blocks_mod64\":%zu,\"workspace_B\":%zu,\"usable_B\":%zu,"
           "\"gather_B\":%zu,\"inplace_B\":%zu,\"cbc\":%zu,\"ecb\":%zu,\"cbc_B\":%zu,\"ecb_B\":%zu,"
           "\"setup\":%zu,\"accept\":%zu,\"send\":%zu,\"recv\":%zu,\"close\":%zu,",
           argv[1], argv[2], drivers[0].name, drivers[1].name, bytes, offset_B, blocks_mod64,
           s->wipe, usable, s->gathered, s->xored, s->cbc, s->ecb, s->cbc_bytes, s->ecb_bytes,
           s->setup, s->accepts, s->sends, s->receives, s->closes);
    printf("\"start_ns\":%" PRIu64 ",\"end_ns\":%" PRIu64 ",\"wall_ns\":%" PRIu64
           ",\"cpu_ns\":%" PRIu64 ",\"user_us\":%" PRIu64 ",\"system_us\":%" PRIu64
           ",\"alloc_ns\":%" PRIu64 ",\"held_ns\":%" PRIu64 ",\"free_ns\":%" PRIu64
           ",\"verify_wall_ns\":%" PRIu64 ",\"verify_cpu_ns\":%" PRIu64 ",",
           a.wall, b.wall, b.wall-a.wall, b.cpu-a.cpu,
           usec(b.usage.ru_utime)-usec(a.usage.ru_utime),
           usec(b.usage.ru_stime)-usec(a.usage.ru_stime),
           alloc_end-alloc_start, free_start-alloc_end, free_end-free_start,
           v1.wall-v0.wall, v1.cpu-v0.cpu);
    printf("\"minflt\":%ld,\"majflt\":%ld,\"nvcsw\":%ld,\"nivcsw\":%ld,"
           "\"peak_pre_kib\":%ld,\"peak_post_kib\":%ld,\"heap_pre_B\":%zu,\"heap_post_B\":%zu,"
           "\"used_pre_B\":%zu,\"used_post_B\":%zu}\n",
           b.usage.ru_minflt-a.usage.ru_minflt, b.usage.ru_majflt-a.usage.ru_majflt,
           b.usage.ru_nvcsw-a.usage.ru_nvcsw, b.usage.ru_nivcsw-a.usage.ru_nivcsw,
           a.usage.ru_maxrss, b.usage.ru_maxrss,
           m0.arena+m0.hblkhd, m1.arena+m1.hblkhd, m0.uordblks+m0.hblkhd, m1.uordblks+m1.hblkhd);
    drop(&f);
    return 0;
}
