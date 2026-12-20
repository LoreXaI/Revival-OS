// SPDX-License-Identifier: GPL-3.0-or-later
/* QK warm RAM probe. Reuses alignment, xorshift and compiler barriers from
 * buildroot/full-system/kernel/dma-cpu-bench.c. Counts logical traffic only.
 * No disk I/O, cache invalidation, DMA calls or privileged operations. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>

enum { KIB = 1024, MIB = 1024 * KIB };
enum operation { READ_WORDS, COPY, WRITE };

static unsigned number(const char *text, unsigned maximum)
{
    char *end;
    if (*text < '1' || *text > '9') return 0;
    errno = 0;
    unsigned long n = strtoul(text, &end, 10);
    return errno || *end || n > maximum ? 0 : (unsigned)n;
}

static int power_of_two(unsigned n)
{
    return n && !(n & (n - 1));
}

static uint64_t ns(clockid_t clock)
{
    struct timespec t;
    if (clock_gettime(clock, &t)) {
        perror("clock_gettime");
        exit(EXIT_FAILURE);
    }
    return (uint64_t)t.tv_sec * UINT64_C(1000000000) + (uint64_t)t.tv_nsec;
}

static void usage_sample(struct rusage *sample)
{
    if (getrusage(RUSAGE_SELF, sample)) {
        perror("getrusage");
        exit(EXIT_FAILURE);
    }
}

static uint32_t *aligned_buffer(unsigned bytes)
{
    void *buffer = NULL;
    int err = posix_memalign(&buffer, 64, bytes);
    if (err) {
        fprintf(stderr, "posix_memalign: %s\n", strerror(err));
        exit(EXIT_FAILURE);
    }
    return buffer;
}

static uint32_t next_word(uint32_t state)
{
    state ^= state << 13;
    state ^= state >> 17;
    return state ^ (state << 5);
}

static uint32_t sum_words(const uint32_t *p, unsigned n)
{
    /* Multiple independent accumulators. All sizes are multiples of 16 B. */
    uint32_t a = 0, b = 0, c = 0, d = 0;
    for (unsigned i = 0; i < n; i += 4) {
        a += p[i];
        b += p[i+1];
        c += p[i+2];
        d += p[i+3];
    }
    return a + b + c + d;
}

static uint64_t run(enum operation op, uint32_t *buffer, const uint32_t *source,
                    unsigned bytes, unsigned passes, unsigned seed)
{
    uint64_t sum = 0;
    for (unsigned i = 0; i < passes; ++i) {
        if (op == READ_WORDS)
            sum += sum_words(buffer, bytes / sizeof(*buffer));
        else if (op == COPY)
            memcpy(buffer, source, bytes);
        else
            memset(buffer, (unsigned char)(seed + i), bytes);
        /* Prevent elision of same-address loads/stores across passes. */
        __asm__ volatile("" : : "r"(buffer), "r"(source) : "memory");
    }
    return sum;
}

static int probe(enum operation op, const char *name, unsigned kib, unsigned mib, unsigned seed)
{
    const unsigned bytes = kib * KIB, words = bytes / sizeof(uint32_t);
    const unsigned logical = mib * MIB, passes = logical / bytes;
    uint32_t *buffer = aligned_buffer(bytes);
    uint32_t *source = op == COPY ? aligned_buffer(bytes) : NULL;
    uint32_t state = seed;
    for (unsigned i = 0; i < words; ++i) {
        state = next_word(state);
        buffer[i] = state;
        if (source) source[i] = state;
    }
    /* One untimed warm pass, then poison the copy target so a missing
     * measured copy cannot be mistaken for the warm result. */
    const uint64_t warm = run(op, buffer, source, bytes, 1, seed + passes);
    if (op == READ_WORDS) __asm__ volatile("" : : "r"(warm) : "memory");
    if (source) memset(buffer, 0, bytes);
    __asm__ volatile("" : : "r"(buffer) : "memory");
    struct rusage before, after;
    usage_sample(&after);
    (void)ns(CLOCK_MONOTONIC);
    (void)ns(CLOCK_PROCESS_CPUTIME_ID);

    usage_sample(&before);
    const uint64_t cpu_start = ns(CLOCK_PROCESS_CPUTIME_ID);
    const uint64_t start = ns(CLOCK_MONOTONIC);
    const uint64_t observed = run(op, buffer, source, bytes, passes, seed);
    const uint64_t end = ns(CLOCK_MONOTONIC);
    const uint64_t cpu_end = ns(CLOCK_PROCESS_CPUTIME_ID);
    usage_sample(&after);

    const uint32_t pattern = (unsigned char)(seed + passes - 1) * UINT32_C(0x01010101);
    uint32_t expected = 0;
    state = seed;
    int valid = end > start && cpu_end > cpu_start;
    for (unsigned i = 0; i < words; ++i) {
        state = next_word(state);
        expected += state;
        if (buffer[i] != (op == WRITE ? pattern : state) || (source && source[i] != state))
            valid = 0;
    }
    if (op == READ_WORDS && observed != (uint64_t)expected * passes) valid = 0;
    free(source);
    free(buffer);
    if (!valid) {
        fputs("RAM verification or timing failed\n", stderr);
        return EXIT_FAILURE;
    }
    int result = printf("{\"schema\":\"qk-ram-v1\",\"operation\":\"%s\","
                        "\"size_KiB\":%u,\"total_MiB\":%u,\"seed\":%u,\"passes\":%u,"
                        "\"logical_B\":%u,\"traffic_B\":%u,"
                        "\"start_ns\":%" PRIu64 ",\"end_ns\":%" PRIu64 ","
                        "\"wall_ns\":%" PRIu64 ",\"cpu_ns\":%" PRIu64 ","
                        "\"minflt\":%ld,\"majflt\":%ld,\"nvcsw\":%ld,\"nivcsw\":%ld,"
                        "\"verified\":true}\n",
                        name, kib, mib, seed, passes, logical, op == COPY ? logical * 2 : logical,
                        start, end, end - start, cpu_end - cpu_start,
                        after.ru_minflt-before.ru_minflt, after.ru_majflt-before.ru_majflt,
                        after.ru_nvcsw-before.ru_nvcsw, after.ru_nivcsw-before.ru_nivcsw);
    return result < 0 || fflush(stdout) ? EXIT_FAILURE : EXIT_SUCCESS;
}

int main(int argc, char **argv)
{
    if (argc == 4 || argc == 5) {
        unsigned kib = number(argv[2], 8192);
        unsigned mib = number(argv[3], 64);
        unsigned seed = argc == 5 ? number(argv[4], 65535) : 1;
        if (kib >= 16 && power_of_two(kib) && power_of_two(mib) && seed && mib * KIB % kib == 0) {
            if (!strcmp(argv[1], "read")) return probe(READ_WORDS, argv[1], kib, mib, seed);
            if (!strcmp(argv[1], "copy")) return probe(COPY, argv[1], kib, mib, seed);
            if (!strcmp(argv[1], "write")) return probe(WRITE, argv[1], kib, mib, seed);
        }
    }
    fputs("Usage: probe read|copy|write SIZE_KiB TOTAL_MiB [SEED]\n", stderr);
    return EXIT_FAILURE;
}
