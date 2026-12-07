#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { KIB = 1024, MIB = 1024 * KIB, SPAN = 8 * MIB };

struct buffers {
    uint32_t *source[3];
    uint32_t *destination;
};

struct operation {
    const char *name;
    unsigned sources;
    void (*run)(struct buffers *, size_t, size_t);
};

static void copy(struct buffers *buffers, size_t offset, size_t size)
{
    memcpy(buffers->destination + offset, buffers->source[0] + offset, size);
}

static void xor3(struct buffers *buffers, size_t offset, size_t size)
{
    const uint32_t *restrict a = buffers->source[0] + offset;
    const uint32_t *restrict b = buffers->source[1] + offset;
    const uint32_t *restrict c = buffers->source[2] + offset;
    uint32_t *restrict dst = buffers->destination + offset;

    for (size_t i = 0; i < size / sizeof(*dst); ++i)
        dst[i] = a[i] ^ b[i] ^ c[i];
}

static uint64_t nanoseconds(clockid_t clock)
{
    struct timespec time;
    if (clock_gettime(clock, &time)) {
        perror("clock_gettime");
        exit(EXIT_FAILURE);
    }
    return (uint64_t)time.tv_sec * UINT64_C(1000000000) + (uint64_t)time.tv_nsec;
}

static uint32_t *allocate(void)
{
    void *buffer = NULL;
    const int error = posix_memalign(&buffer, 64, SPAN);
    if (error) {
        fprintf(stderr, "posix_memalign: %s\n", strerror(error));
        exit(EXIT_FAILURE);
    }
    return buffer;
}

static void fill(uint32_t *buffer, uint32_t seed)
{
    for (size_t i = 0; i < SPAN / sizeof(*buffer); ++i) {
        seed ^= seed << 13;
        seed ^= seed >> 17;
        seed ^= seed << 5;
        buffer[i] = seed;
    }
}

static int verify(const struct operation *op, const struct buffers *buffers, size_t span)
{
    for (size_t i = 0; i < span / sizeof(uint32_t); ++i) {
        uint32_t expected = buffers->source[0][i];
        for (unsigned j = 1; j < op->sources; ++j)
            expected ^= buffers->source[j][i];
        if (buffers->destination[i] != expected) {
            fprintf(stderr, "%s output mismatch at byte %zu\n", op->name, i * sizeof(uint32_t));
            return 0;
        }
    }
    return 1;
}

static int measure(const char *platform, const struct operation *op,
                   struct buffers *buffers, size_t size, size_t span,
                   size_t batch_bytes, unsigned samples)
{
    const size_t words = size / sizeof(uint32_t);
    const size_t span_words = span / sizeof(uint32_t);
    const size_t iterations = (batch_bytes > span ? batch_bytes : span) / size;
    const char *mode = span == size ? "reuse" : "stream";

    for (unsigned sample = 1; sample <= samples; ++sample) {
        if (span == size) op->run(buffers, 0, size);
        memset(buffers->destination, 0x5a, span);

        size_t offset = 0;
        const uint64_t cpu_start = nanoseconds(CLOCK_THREAD_CPUTIME_ID);
        const uint64_t wall_start = nanoseconds(CLOCK_MONOTONIC);
        for (size_t i = 0; i < iterations; ++i) {
            op->run(buffers, offset, size);
            /* Keep stores observable with GCC even when the buffers are reused. */
            __asm__ volatile("" : : "r"(buffers->destination) : "memory");
            offset += words;
            if (offset == span_words) offset = 0;
        }
        const uint64_t wall = nanoseconds(CLOCK_MONOTONIC) - wall_start;
        const uint64_t cpu = nanoseconds(CLOCK_THREAD_CPUTIME_ID) - cpu_start;

        if (!wall || !cpu || !verify(op, buffers, span)) return 0;
        const double payload = (double)iterations * (double)size;
        printf("%s\t%s\t%s\t%u\t%zu\t%zu\t%u\t%zu\t%" PRIu64 "\t%" PRIu64
               "\t%.3f\t%.3f\t%.4f\n", platform, mode, op->name, op->sources,
               size, span, sample, iterations, wall, cpu, (double)wall / iterations / 1e3,
               payload / MIB * 1e9 / wall, (double)cpu / payload);
    }
    return 1;
}

static unsigned parse(const char *text, unsigned maximum)
{
    char *end;
    errno = 0;
    if (*text < '1' || *text > '9') return 0;
    const unsigned long value = strtoul(text, &end, 10);
    if (errno || *end || value > maximum) return 0;
    return (unsigned)value;
}

int main(int argc, char **argv)
{
    const unsigned samples = argc >= 3 ? parse(argv[2], 100) : 9;
    const unsigned batch_mib = argc >= 4 ? parse(argv[3], 256) : 16;
    if (argc < 2 || argc > 4 || !samples || batch_mib < 4 ||
        (strcmp(argv[1], "pc") && strcmp(argv[1], "arm926-qemu") && strcmp(argv[1], "ts419p"))) {
        fprintf(stderr, "Usage: %s pc|arm926-qemu|ts419p [samples: 1..100] [batch MiB: 4..256]\n", argv[0]);
        return EXIT_FAILURE;
    }

    const char *platform = argv[1];
    const size_t sizes[] = {4 * KIB, 16 * KIB, 64 * KIB, 256 * KIB, MIB, 4 * MIB};
    const struct operation ops[] = {{"memcpy", 1, copy}, {"xor3", 3, xor3}};
    const uint32_t seeds[] = {UINT32_C(0xe172c89b), UINT32_C(0x437aa236), UINT32_C(0xa6c7492d)};
    struct buffers buffers = {.destination = allocate()};

    for (unsigned i = 0; i < 3; ++i) {
        buffers.source[i] = allocate();
        fill(buffers.source[i], seeds[i]);
    }
    puts("platform\tmode\toperation\tsources\tblock_bytes\tspan_per_buffer_bytes\tsample\titerations"
         "\twall_ns\tcpu_ns\twall_us_per_operation\tmib_per_second\tcpu_ns_per_byte");
    int status = EXIT_SUCCESS;
    for (size_t i = 0; i < sizeof(sizes) / sizeof(*sizes); ++i) {
        for (size_t op = 0; op < sizeof(ops) / sizeof(*ops); ++op) {
            if (!measure(platform, &ops[op], &buffers, sizes[i], sizes[i], batch_mib * MIB, samples) ||
                !measure(platform, &ops[op], &buffers, sizes[i], SPAN, batch_mib * MIB, samples)) {
                status = EXIT_FAILURE;
                goto finish;
            }
        }
    }

finish:
    for (unsigned i = 0; i < 3; ++i) free(buffers.source[i]);
    free(buffers.destination);
    return status;
}
