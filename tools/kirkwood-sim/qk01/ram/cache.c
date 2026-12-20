// SPDX-License-Identifier: GPL-3.0-or-later
/* BUS-01. One bounded point per invocation. Build with -fno-builtin-memcpy.
 * Share the RAM probe's clocks, aligned allocation, parsing and PRNG. */
#define main qk_probe_entry
#include "probe.c"
#undef main

enum { LINE = 32, SPAN = 4 * MIB, LOOKUPS = 1 << 20 };
struct node {
    uint32_t next;
    uint32_t seen;
    uint32_t padding[6];
};
_Static_assert(sizeof(struct node) == LINE, "line layout");

struct point {
    const char *operation;
    unsigned replica, size, span, src, dst, stride, count, logical, traffic;
    struct rusage before, after;
    uint64_t start, end, cpu_start, cpu_end;
};

static void begin(struct point *p)
{
    usage_sample(&p->after);
    (void)ns(CLOCK_MONOTONIC);
    (void)ns(CLOCK_PROCESS_CPUTIME_ID);
    usage_sample(&p->before);
    p->cpu_start = ns(CLOCK_PROCESS_CPUTIME_ID);
    p->start = ns(CLOCK_MONOTONIC);
}

static void end(struct point *p)
{
    p->end = ns(CLOCK_MONOTONIC);
    p->cpu_end = ns(CLOCK_PROCESS_CPUTIME_ID);
    usage_sample(&p->after);
}

static int chase(struct point *p)
{
    const unsigned n = p->size / LINE;
    struct node *nodes = (void *)aligned_buffer(p->size);
    uint32_t random = p->replica;
    for (unsigned i = 0; i < n; ++i) {
        nodes[i].next = i;
        nodes[i].seen = 0;
    }
    /* Sattolo shuffle. Choosing j strictly below i creates one cycle. */
    for (unsigned i = n - 1; i; --i) {
        random = next_word(random);
        unsigned j = random % i;
        uint32_t tmp = nodes[i].next;
        nodes[i].next = nodes[j].next;
        nodes[j].next = tmp;
    }
    /* Only the index word is loaded. Each next address depends on it. */
    const volatile struct node *links = nodes;
    unsigned index = 0;
    for (unsigned i = 0; i < n; ++i) index = links[index].next;
    int valid = index == 0;
    begin(p);
    for (unsigned i = 0; i < LOOKUPS; ++i) index = links[index].next;
    end(p);
    if (index != 0) valid = 0;
    for (unsigned i = 0; i < n; ++i) {
        if (index >= n || nodes[index].seen) {
            valid = 0;
            break;
        }
        nodes[index].seen = 1;
        index = nodes[index].next;
    }
    free(nodes);
    p->span = p->size;
    p->stride = LINE;
    p->count = LOOKUPS;
    p->logical = p->traffic = LOOKUPS * sizeof(uint32_t);
    return valid && index == 0;
}

/* Place every block at the specified offset from a 64-byte boundary.
 * Only whole slots are used. Include private guard bytes around the span. */
static void copies(const struct point *p, const unsigned char *src, unsigned char *dst,
                   unsigned count, unsigned slots)
{
    unsigned slot = 0;
    for (unsigned i = 0; i < count; ++i) {
        unsigned offset = slot * p->stride;
        memcpy(dst + p->dst + offset, src + p->src + offset, p->size);
        __asm__ volatile("" : : "r"(src), "r"(dst) : "memory");
        if (++slot == slots) slot = 0;
    }
}

static int aligned_copy(struct point *p)
{
    p->span = SPAN;
    p->stride = ((p->size + 63) / 64) * 64;
    p->count = (8 * MIB + p->size - 1) / p->size;
    p->logical = p->count * p->size;
    p->traffic = 2 * p->logical;
#ifdef QK_CACHE_LINES
    if (!strcmp(p->operation, "reuse"))
        p->span = p->stride;
    const unsigned slots = p->span / p->stride, bytes = p->span + 64;
#else
    const unsigned slots = SPAN / p->stride, bytes = SPAN + 64;
#endif
    uint32_t *words = aligned_buffer(bytes);
    unsigned char *src = (void *)words, *dst = (void *)aligned_buffer(bytes);
    uint32_t state = p->replica;
    for (unsigned i = 0; i < bytes / sizeof(*words); ++i) {
        state = next_word(state);
        words[i] = state;
    }
    copies(p, src, dst, slots, slots);
    memset(dst, 0x5a, bytes);
    __asm__ volatile("" : : "r"(dst) : "memory");
    begin(p);
    copies(p, src, dst, p->count, slots);
    end(p);

    /* Each complete slot must match, gaps, prefix and tail must be untouched. */
    int valid = 1;
    state = p->replica;
    for (unsigned i = 0; i < bytes / sizeof(*words); ++i) {
        state = next_word(state);
        if (words[i] != state) valid = 0;
    }
    unsigned cursor = 0;
    for (unsigned i = 0; i < slots; ++i) {
        const unsigned offset = i * p->stride;
        while (cursor < p->dst + offset)
            if (dst[cursor++] != 0x5a) valid = 0;
        if (memcmp(src + p->src + offset, dst + cursor, p->size)) valid = 0;
        cursor += p->size;
    }
    while (cursor < bytes)
        if (dst[cursor++] != 0x5a) valid = 0;
    free(words);
    free(dst);
    return valid;
}

static int emit(const struct point *p, int valid)
{
    if (!valid || p->end <= p->start || p->cpu_end <= p->cpu_start) {
        fputs("cache verification or timing failed\n", stderr);
        return EXIT_FAILURE;
    }
    const uint64_t wall = p->end - p->start;
    int rc = printf("{\"schema\":\"qk-cache-v1\",\"operation\":\"%s\","
                    "\"replica\":%u,\"seed\":%u,\"size_B\":%u,\"span_B\":%u,"
                    "\"src_offset\":%u,\"dst_offset\":%u,\"stride_B\":%u,"
                    "\"accesses\":%u,\"logical_B\":%u,\"traffic_B\":%u,"
                    "\"start_ns\":%" PRIu64 ",\"end_ns\":%" PRIu64 ",\"wall_ns\":%" PRIu64 ","
                    "\"cpu_start_ns\":%" PRIu64 ",\"cpu_end_ns\":%" PRIu64 ",\"cpu_ns\":%" PRIu64 ","
                    "\"minflt\":%ld,\"majflt\":%ld,\"nvcsw\":%ld,\"nivcsw\":%ld,"
                    "\"ns_per_access\":%.6f,\"verified\":true}\n",
                    p->operation, p->replica, p->replica, p->size, p->span, p->src, p->dst,
                    p->stride, p->count, p->logical, p->traffic, p->start, p->end, wall,
                    p->cpu_start, p->cpu_end, p->cpu_end-p->cpu_start,
                    p->after.ru_minflt-p->before.ru_minflt, p->after.ru_majflt-p->before.ru_majflt,
                    p->after.ru_nvcsw-p->before.ru_nvcsw, p->after.ru_nivcsw-p->before.ru_nivcsw,
                    (double)wall / p->count);
    return rc < 0 || fflush(stdout) ? EXIT_FAILURE : EXIT_SUCCESS;
}

#if defined(QK_CACHE_FACTORIAL) || defined(QK_CACHE_WORDS)
enum { LAST_REPLICA = 4, FULL_GRID = 1 };
#else
enum { LAST_REPLICA = 3, FULL_GRID = 0 };
#endif

int main(int argc, char **argv)
{
    struct point p = {0};
#ifdef QK_CACHE_LINES
    if (argc != 6 || (strcmp(argv[1], "copy") && strcmp(argv[1], "reuse")))
        return EXIT_FAILURE;
    p.operation = argv[1];
    p.size = number(argv[2], 256*KIB);
#ifdef QK_CACHE_OBSERVED
    p.src = number(argv[3], 63);
    p.dst = number(argv[4], 63);
#else
    p.src = number(argv[3], 33);
    p.dst = number(argv[4], 33);
#endif
    p.replica = number(argv[5], 2);
    if (!p.replica || p.size < 31 || (!p.src && strcmp(argv[3], "0")) ||
        (!p.dst && strcmp(argv[4], "0")))
        return EXIT_FAILURE;
    return emit(&p, aligned_copy(&p));
#endif
    if (!FULL_GRID && argc == 4 && !strcmp(argv[1], "chase")) {
        p.operation = "chase";
        p.size = number(argv[2], 8192) * KIB;
        p.replica = number(argv[3], 3);
        if (p.replica && p.size >= 4*KIB && power_of_two(p.size) && p.size != 4*MIB)
            return emit(&p, chase(&p));
    }
    if (argc == 6 && !strcmp(argv[1], "copy")) {
        p.operation = "copy";
        p.size = number(argv[2], MIB);
        p.replica = number(argv[5], LAST_REPLICA);
#ifdef QK_CACHE_WORDS
        p.src = number(argv[3], 32);
        p.dst = number(argv[4], 32);
        if (p.replica && p.replica <= 2 && p.size == 120*KIB &&
#ifdef QK_CACHE_LAYOUT
            (p.src == 24 || p.src == 25) &&
            (!strcmp(argv[4], "0") || p.dst == 16 || p.dst == 24))
#else
            (!strcmp(argv[3], "0") || (p.src >= 4 && power_of_two(p.src))) &&
            (!strcmp(argv[4], "0") || (p.dst >= 4 && power_of_two(p.dst))))
#endif
            return emit(&p, aligned_copy(&p));
#else
        if ((!strcmp(argv[3], "0") || !strcmp(argv[3], "1")) &&
            (!strcmp(argv[4], "0") || !strcmp(argv[4], "1"))) {
            p.src = argv[3][0] == '1';
            p.dst = argv[4][0] == '1';
            if (p.replica && (FULL_GRID || p.src <= p.dst) &&
                (p.size == 64 || p.size == 1500 || p.size == 4096 ||
                 p.size == 120*KIB || p.size == MIB))
                return emit(&p, aligned_copy(&p));
        }
#endif
    }
    fputs(FULL_GRID ? "Usage: cache copy SIZE_B SRC_OFFSET DST_OFFSET REP\n" :
          "Usage: cache chase SIZE_KiB REP | cache copy SIZE_B SRC_OFFSET DST_OFFSET REP\n", stderr);
    return EXIT_FAILURE;
}
