/* SPDX-License-Identifier: GPL-3.0-or-later
 * Offline ARM fixture only. Reuse the r5 test oracle, including its synthetic
 * data+1 source. Count alignment residues, never log pointers or contents. */
#define main original_test_main
#include "test.c"
#undef main

static unsigned aligned, allocations, copies, src_mod32, dst_mod32;
static uintptr_t expected;
extern void *__real_malloc(size_t);
extern void *__real_memcpy(void *, const void *, size_t);

void *__wrap_malloc(size_t n)
{
    if (n != sizeof(struct workspace) + BATCH)
        return __real_malloc(n);
    void *base = NULL;
    if (aligned) {
        if (posix_memalign(&base, 32, n) != 0)
            return NULL;
    } else {
        base = __real_malloc(n);
    }
    CHECK(base != NULL);
    ++allocations;
    expected = (uintptr_t)base + sizeof(struct workspace);
    return base;
}

void *__wrap_memcpy(void *dst, const void *src, size_t n)
{
    if (n == BATCH) {
        CHECK((uintptr_t)dst == expected);
        unsigned residue = (uintptr_t)src % 32;
        CHECK(!copies || src_mod32 == residue);
        src_mod32 = residue;
        dst_mod32 = (uintptr_t)dst % 32;
        ++copies;
    }
    return __real_memcpy(dst, src, n);
}

int main(int argc, char **argv)
{
    CHECK(argc == 2);
    aligned = !strcmp(argv[1], "aligned");
    CHECK(aligned || !strcmp(argv[1], "standard"));
    CHECK(sizeof(struct workspace) == 32 && BATCH == 120 * 1024);
    batch = BATCH;
    fprintf(stderr, "mode,reply,message_B,allocations,full_copies,src_mod32,dst_mod32\n");
    for (unsigned i = 0; i < 7; ++i) {
        allocations = copies = 0;
        size_t msg = i == 6 ? 1048576 + 80 : LIMIT;
        test_length(NETTLE_FIXTURE, msg);
        CHECK(allocations == 1 && copies == (msg + PREFIX) / BATCH - 1);
        CHECK(!aligned || dst_mod32 == 0);
        fprintf(stderr, "%s,%u,%zu,%u,%u,%u,%u\n", argv[1], i+1, msg,
                allocations, copies, src_mod32, dst_mod32);
        expected = 0;
    }
    return 0;
}
