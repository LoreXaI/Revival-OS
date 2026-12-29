// SPDX-License-Identifier: GPL-2.0-only
/* Experimental ARM-state predicates. Each LDMIA pair advances both inputs
 * by 16 bytes without changing flags. The second group therefore preserves
 * any mismatch in the first. Only the first CMP starts a fresh comparison. */
#define LOAD16 "ldmia %[a]!, {r3-r6}\n\t" "ldmia %[b]!, {r7-r9, ip}\n\t"
#define OTHER3 "cmpeq r4, r8\n\t" "cmpeq r5, r9\n\t" "cmpeq r6, ip\n\t"
#define LINE32 LOAD16 "cmp r3, r7\n\t" OTHER3 LOAD16 "cmpeq r3, r7\n\t" OTHER3
#define IO : [a] "+&r" (a), [b] "+&r" (b), [n] "+&r" (len) \
           : : "r3", "r4", "r5", "r6", "r7", "r8", "r9", "ip", "cc", "memory"

static noinline bool u32(struct mddev *mddev, const void *a, const void *b, unsigned len)
{
    if (len != PAGE_SIZE || !IS_ALIGNED((unsigned long)a | (unsigned long)b, 4)
        || !test_bit(MD_RECOVERY_CHECK, &mddev->recovery))
        return memcmp(a, b, len) != 0;
    BUILD_BUG_ON(PAGE_SIZE % 32);
    asm("1: " LINE32
        "bne 2f\n\t"
        "subs %[n], %[n], #32\n\t"
        "bne 1b\n"
        "2:" IO);
    return len != 0;
}

/* 127 iterations, then one unhinted line. Require full line alignment. */
static noinline bool u32_pld(struct mddev *mddev, const void *a, const void *b, unsigned len)
{
    if (len != PAGE_SIZE || !IS_ALIGNED((unsigned long)a | (unsigned long)b, 32)
        || !test_bit(MD_RECOVERY_CHECK, &mddev->recovery))
        return memcmp(a, b, len) != 0;
    BUILD_BUG_ON(PAGE_SIZE % 32 || PAGE_SIZE < 64);
    len -= 32;
    asm("1: pld [%[a], #32]\n\t"
        "pld [%[b], #32]\n\t"
        LINE32
        "bne 2f\n\t"
        "subs %[n], %[n], #32\n\t"
        "bne 1b\n\t"
        LINE32
        "movne %[n], #1\n"
        "2:" IO);
    return len != 0;
}
#undef IO
#undef LINE32
#undef OTHER3
#undef LOAD16
