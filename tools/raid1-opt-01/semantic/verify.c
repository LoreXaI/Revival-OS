// SPDX-License-Identifier: GPL-2.0-only
/* Synthetic, user space only. The generated inputs come from MEM-04C and Linux. */
#include "prefix.inc"
#include <stdbool.h>
#define BITS_PER_LONG (8*sizeof(unsigned long))
#define BITMAP_LAST_WORD_MASK(n) (~0UL >> (-(n) & (BITS_PER_LONG-1)))
#define IS_ALIGNED(x, a) (((x) & ((a)-1)) == 0)
#define BUILD_BUG_ON(x) _Static_assert(!(x), #x)
#define unlikely(x) __builtin_expect(!!(x), 0)
#define likely(x) __builtin_expect(!!(x), 1)
#ifdef __arm__
#define CONFIG_CPU_32v5 1
#define CONFIG_ARM 1
#endif

#include "bitmap.inc"
static unsigned fallback, repaired, compared;
FN int counted(const void *p, const void *q, size_t n)
{
    fallback++;
    return reference(p,q,n);
}

static unsigned char x[MAXP*P] __attribute__((aligned(P)));
static unsigned char y[MAXP*P] __attribute__((aligned(P)));
#include "devices.inc"

#define noinline __attribute__((__noinline__))
#define memcmp counted
#ifdef MODULE_BODY
_Static_assert(__builtin_offsetof(struct mddev, recovery) == 384, "H3 offset");
extern bool raid1_different(struct mddev *, const void *, const void *, unsigned);
#include "process.inc"
#else
#include "checks.inc"
#endif
#undef memcmp

#ifdef REF
static bool raid1_different(struct mddev *md, const void *a, const void *b, unsigned len)
{
    (void)md;
    return counted(a,b,len) != 0;
}
#endif

static int specialized(int check, const void *a, const void *b, unsigned n)
{
    return FAST && check && n == P &&
        !(((uintptr_t)a | (uintptr_t)b) & (sizeof(unsigned long) - 1));
}

/* Validate the call policy separately from equality, also for failed reads. */
static void policy(int check, int mode, int n)
{
    unsigned full=n/P, tail=(n%P)!=0, calls=full+tail;
    if (mode == 2 || mode == 6) calls=1;
    if (mode == 4 || mode == 5) calls=0;
    unsigned expected = FAST && check && calls ? tail : calls;
    REQUIRE(fallback == expected);
    if (!check) repaired++;
    compared += calls;
}
#include "decisions.inc"

static unsigned tests, fast;
static void check(const void *a, const void *b, size_t n, int different)
{
    struct mddev md={.recovery=0x380};
    fallback=0;
    REQUIRE(raid1_different(&md,a,b,n) == different);
    int expected=specialized(1,a,b,n);
    REQUIRE(fallback == (unsigned)!expected);
    fast+=expected;
    tests++;
}
#include "bounds.inc"

#ifdef __arm__
/* ARM EABI. Preserve the caller's register bank, seed r4..r11, check the
 * sentinel values after both paths through the real compiled predicate. */
extern int abi(struct mddev *, const void *, const void *, unsigned);
__asm__(".text\n.arm\n.align 2\n.type abi,%function\n"
    "abi: push {r4-r11,ip,lr}\n"
    "mov r4,#4\n mov r5,#5\n mov r6,#6\n mov r7,#7\n"
    "mov r8,#8\n mov r9,#9\n mov r10,#10\n mov r11,#11\n"
    "bl probe\n"
    "cmp r4,#4\n cmpeq r5,#5\n cmpeq r6,#6\n cmpeq r7,#7\n"
    "cmpeq r8,#8\n cmpeq r9,#9\n cmpeq r10,#10\n cmpeq r11,#11\n"
    "movne r0,#2\n pop {r4-r11,ip,pc}\n.size abi,.-abi\n");
__attribute__((used)) int probe(struct mddev *md,const void *a,const void *b,unsigned n)
{
    return raid1_different(md,a,b,n);
}
static unsigned abi_test(void)
{
    struct mddev md={.recovery=0x380};
    memcpy(y,x,P);
    REQUIRE(!abi(&md,x,y,P));
    y[P-1]^=1;
    REQUIRE(abi(&md,x,y,P)==1);
    REQUIRE(!abi(&md,x,y,P-1));
    md.recovery=0x180;
    REQUIRE(abi(&md,x,y,P)==1);
    return 4;
}
#else
static unsigned abi_test(void) { return 0; }
#endif

int main(void)
{
    test();
    REQUIRE(tests == 159746);
    unsigned original=tests;
    /* Inaccessible pages on both sides, inputs read-only, no writable alias. */
    unsigned char *m=mmap(NULL,5*P,PROT_NONE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    REQUIRE(m!=MAP_FAILED);
    REQUIRE(!mprotect(m+P,P,PROT_READ) && !mprotect(m+3*P,P,PROT_READ));
    check(m+P,m+3*P,P,0);
    check(m+P,m+P,P,0);
    REQUIRE(!munmap(m,5*P));
    /* Ensure no cancellation between two mismatches at a page boundary. */
    memcpy(y,x,sizeof(x));
    y[P-1]^=0x40; y[P]^=0x40;
    check(x,y,P,1);
    check(x+P,y+P,P,1);
    check(x+1,y+1,P,1);
    check(x,y,P-1,0);
    check(x+P+1,y+P+1,P,0);
    printf("MEM04C %u extra %u fast %u abi %u\n",original,tests-original,fast,abi_test());
    decision_test();
    printf("repair_cases %u compared %u\n",repaired,compared);
    return 0;
}
