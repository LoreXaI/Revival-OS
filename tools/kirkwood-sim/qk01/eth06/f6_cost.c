// SPDX-License-Identifier: GPL-3.0-or-later
/* Host timing for the offline S1 fixture. No sockets outside AF_ALG. */
#define main s1_test_main
#include "test.c"
#undef main
#include <time.h>

static unsigned long long ns(clockid_t clock)
{
    struct timespec t;
    CHECK(clock_gettime(clock, &t) == 0);
    return 1000000000ULL * t.tv_sec + t.tv_nsec;
}

static void trial(unsigned id, unsigned round, unsigned slot, int choice,
                  unsigned kib, unsigned offset)
{
    static const char *names[] = {"direct", "split144", "iov", "iov_first128"};
    static const unsigned capacities[] = {122880, 130560, 131040, 131072, 131216, 135168};
    struct fixture f;
    lab.layout = choice / 6;
    batch = lab.batch = lab.layout == IOV_FIRST128 ? 131216 : capacities[choice % 6];
    size_t bytes = kib * 1024;
    init(&f, HOST_AESNI, bytes + 80, id);
    /* Match observed 56 mod 64 and an aligned control. oracle() uses data+1. */
    void *base = NULL;
    CHECK(!posix_memalign(&base, 4096, bytes + 8192));
    uint8_t *payload = (uint8_t *)base + 4096 + offset;
    memcpy(payload, f.data+1, bytes);
    uint8_t *saved = f.data;
    f.data = payload - 1;
    f.tx.v[2].iov_base = payload;
    CHECK(valid(&f.tx, f.key));
    unsigned long long start = ns(CLOCK_MONOTONIC), cpu = ns(CLOCK_THREAD_CPUTIME_ID);
    enum outcome result = tx_read(&f.tx, f.key);
    cpu = ns(CLOCK_THREAD_CPUTIME_ID) - cpu;
    unsigned long long elapsed = ns(CLOCK_MONOTONIC) - start;
    CHECK(result == SEALED && atomic_load(&f.tx.gate) == PUBLISHED);
    oracle(&f, false);
    const struct counters *s = &f.tx.stats;
    CHECK(s->sends == s->receives && s->sends == s->cbc + s->ecb && s->accepts == 2);
    printf("%u,%u,%s,%zu,%u,%u,%zu,%zu,%zu,%llu,%llu\n", round, slot,
           names[lab.layout], batch, kib, offset, s->cbc, s->ecb, s->gathered, cpu, elapsed);
    f.data = saved;
    free(base);
    drop(&f);
}

int main(void)
{
    unsigned id = 0;
    const unsigned reads[] = {256,1024,2048,8192};
    puts("round,slot,mode,batch_B,read_KiB,offset,cbc,ecb,gather_B,cpu_ns,wall_ns");
    /* Three rotations and their reversals per size. Each cell has six observations. */
    for (unsigned r = 0; r < 6; ++r)
        for (unsigned j = 0; j < 4; ++j)
            for (unsigned a = 0; a < 2; ++a)
                for (unsigned s = 0; s < 19; ++s) {
                    unsigned k = ((r % 2 ? 18-s : s)*7 + 5*(r/2)) % 19;
                    trial(++id, r, s, k, reads[(j+r)%4], ((r+a)%2)*56);
                }
    return 0;
}
