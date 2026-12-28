// SPDX-License-Identifier: GPL-2.0-only
#include <stdbool.h>
#define BITS_PER_LONG (8*sizeof(unsigned long))
#define BITMAP_LAST_WORD_MASK(n) (~0UL >> (-(n) & (BITS_PER_LONG-1)))
#include "bitmap.inc"  /* direct implementation from the pinned tree */

FN int bitmap(const void *a,const void *b,size_t n)
{
    if(n!=P || (((uintptr_t)a|(uintptr_t)b)&(sizeof(unsigned long)-1)))
        return reference(a,b,n)!=0;
    return !__bitmap_equal(a,b,8*P);
}

#ifdef __arm__
/* ARM state, AAPCS. Compare only. No CP15 access, cache maintenance or PLD. */
extern int lines(const void *,const void *,size_t);
__asm__(".text\n.arm\n.align 2\n.global lines\n.type lines,%function\n"
        "lines:\n cmp r2,#4096\n bne reference\n orr r3,r0,r1\n"
        " tst r3,#3\n bne reference\n push {r4-r9}\n"
        "1: ldmia r0!,{r3-r6}\n ldmia r1!,{r7-r9,ip}\n"
        "cmp r3,r7\n cmpeq r4,r8\n cmpeq r5,r9\n cmpeq r6,ip\n"
        "bne 2f\n subs r2,r2,#16\n bne 1b\n mov r0,#0\n b 3f\n"
        "2: mov r0,#1\n 3: pop {r4-r9}\n bx lr\n.size lines,.-lines\n");
#define ARM_METHOD ,lines
#else
#define ARM_METHOD
#endif
