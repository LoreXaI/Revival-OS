// SPDX-License-Identifier: GPL-2.0-only
/* User-space RAM test derived from MEM-04C RAM1 and RAID1-OPT-01 semantic.
 * The only MD field simulated is the recovery word. No device access. */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
#if !defined(__arm__) || defined(__thumb__) || !defined(__ARM_ARCH_5TE__)
#error ARMv5TE ARM state required
#endif
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"RAM2 fail %d\n",__LINE__); exit(1); } } while (0)
#define CONFIG_CPU_32v5 1
#define CONFIG_ARM 1
#define PAGE_SIZE 4096
#define MD_RECOVERY_CHECK 9
#define test_bit(bit, p) ((*(p) >> (bit)) & 1UL)
#define IS_ALIGNED(x, a) (((x) & ((a)-1)) == 0)
#define BUILD_BUG_ON(x) _Static_assert(!(x), #x)
#define noinline __attribute__((__noinline__,__noclone__))
struct mddev { unsigned char pad[384]; unsigned long recovery; };
_Static_assert(sizeof(unsigned long) == 4, "ARM32");
static unsigned fallback;
static noinline int counted(const void *a, const void *b, size_t n)
{
    fallback++;
    return memcmp(a,b,n);
}
#define memcmp counted
#include "baseline.inc"
#include "variants.h"
#undef memcmp
typedef bool (*predicate)(struct mddev *, const void *, const void *, unsigned);
static predicate const methods[] = { c4, original, u32, u32_pld };
static struct mddev md = { .recovery = 1UL << MD_RECOVERY_CHECK };
enum { P=PAGE_SIZE, N=4, DOSE=1024, L=8 };
static unsigned char pool[513*P] __attribute__((aligned(P)));
static const struct { unsigned pages, gap; } layouts[L] = {
    {1,16},{1,17},{16,16},{16,17},{16,256},{16,257},{256,256},{256,257}
};

/* AAPCS32. Fifth argument is the predicate. Keep SP 8-byte aligned. */
extern unsigned abi(struct mddev *, const void *, const void *, unsigned, predicate);
__asm__(".text\n.arm\n.align 2\n.type abi,%function\n"
        "abi: push {r4-r11,ip,lr}\n"
        "mov r4,#4\n mov r5,#5\n mov r6,#6\n mov r7,#7\n"
        "mov r8,#8\n mov r9,#9\n mov r10,#10\n mov r11,#11\n"
        "ldr ip,[sp,#40]\n blx ip\n"
        "cmp r4,#4\n cmpeq r5,#5\n cmpeq r6,#6\n cmpeq r7,#7\n"
        "cmpeq r8,#8\n cmpeq r9,#9\n cmpeq r10,#10\n cmpeq r11,#11\n"
        "movne r0,#2\n pop {r4-r11,ip,pc}\n.size abi,.-abi\n");

static unsigned cases;
static void test(const unsigned char *a, const unsigned char *b, unsigned n, bool different)
{
    for (unsigned k=0;k<N;k++) {
        unsigned mask = k==3 ? 31 : 3;
        bool slow = !md.recovery || n!=P || (((uintptr_t)a | (uintptr_t)b) & mask);
        unsigned prev=fallback;
        CHECK(abi(&md,a,b,n,methods[k]) == different);
        CHECK(fallback-prev == (unsigned)slow);
    }
    cases++;
}

static void smoke(void)
{
    unsigned char *a=pool,*b=pool+P;
    for (unsigned j=0;j<P;j++) {
        b[j] ^= 1u << (j%8);
        test(a,b,P,true);
        b[j]=a[j];
    }
    test(a,b,P,false);
    b[0]^=1; b[16]^=1; test(a,b,P,true);
    b[0]^=1; b[16]^=1;
    b[3584]^=1;
    test(a,b,3584,false);
    test(a,b,3585,true);
    md.recovery=0;
    test(a,b,P,true);
    md.recovery=1UL << MD_RECOVERY_CHECK;
    b[3584]=a[3584];
}

/* Validation only. Both inputs bounded by inaccessible pages. */
static void guards(void)
{
    unsigned char *m=mmap(NULL,5*P,PROT_NONE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    CHECK(m!=MAP_FAILED);
    unsigned char *a=m+P,*b=m+3*P;
    CHECK(!mprotect(a,P,PROT_READ|PROT_WRITE) && !mprotect(b,P,PROT_READ|PROT_WRITE));
    memcpy(a,pool,P); memcpy(b,pool,P);
    for (unsigned n=0;n<=P;n++) {
        test(a+P-n,b+P-n,n,false);
        if (n) {
            b[P-1]^=1; test(b+P-n,a+P-n,n,true); b[P-1]^=1;
            b[P-n]^=1; test(a+P-n,b+P-n,n,true); b[P-n]^=1;
        }
    }
    CHECK(!mprotect(a,P,PROT_READ) && !mprotect(b,P,PROT_READ));
    test(a,b,P,false); test(b,a,P,false); test(a,a,P,false);
    CHECK(!munmap(m,5*P));
    a=pool; b=pool+3*P;
    memset(a,0,P+32); memset(b,0,P+32);
    for (unsigned x=0;x<32;x++) for (unsigned y=0;y<32;y++) {
        test(a+x,b+y,P,false);
        b[y+P-1]=1; test(b+y,a+x,P,true); b[y+P-1]=0;
    }
}

struct row { uint64_t wall,cpu; long minor,major,vol,inv; unsigned pass,i,k; };
static struct row rows[L*N*N];
static uint64_t ns(clockid_t id)
{
    struct timespec t;
    CHECK(!clock_gettime(id,&t));
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}

static void trial(unsigned i,unsigned k,unsigned pass,struct row *r)
{
    struct rusage a,b;
    predicate volatile f=methods[k];
    int pages=layouts[i].pages, gap=layouts[i].gap;
    CHECK(pages<=gap && gap+pages<=513 && DOSE%pages==0);
    for (int j=pages-1;j>=0;j--)
        CHECK(!f(&md,pool+j*P,pool+(j+gap)*P,P));
    CHECK(!getrusage(RUSAGE_SELF,&a));
    uint64_t w=ns(CLOCK_MONOTONIC),c=ns(CLOCK_PROCESS_CPUTIME_ID);
    for (int left=DOSE;left>0;left-=pages)
        for (int j=pages-1;j>=0;j--)
            CHECK(!f(&md,pool+j*P,pool+(j+gap)*P,P));
    c=ns(CLOCK_PROCESS_CPUTIME_ID)-c;
    w=ns(CLOCK_MONOTONIC)-w;
    CHECK(!getrusage(RUSAGE_SELF,&b));
    *r=(struct row){w,c,b.ru_minflt-a.ru_minflt,b.ru_majflt-a.ru_majflt,
                    b.ru_nvcsw-a.ru_nvcsw,b.ru_nivcsw-a.ru_nivcsw,pass,i,k};
}

int main(int argc,char **argv)
{
    CHECK(argc==2 && getpid()!=1 && sysconf(_SC_PAGESIZE)==P);
    if (!strcmp(argv[1],"trace-v2")) {
        /* One equal page per predicate. Only QEMU traces this entry. */
        alarm(12);
        test(pool,pool+P,P,false);
        CHECK(!fallback);
        return 0;
    }
    bool dry=!strcmp(argv[1],"verify-v2");
    CHECK(dry || !strcmp(argv[1],"ram-v2"));
    alarm(dry?60:12);
    for (size_t j=0;j<sizeof(pool);j++)
        pool[j]=(unsigned char)((j%P)*97u+(j%P)/256u);
    smoke();
    if (dry) {
        guards();
        printf("VERIFY2 %u %u %u\n",cases,cases*N,fallback);
        CHECK(!fflush(stdout));
        return 0;
    }
    unsigned n=0, baseline=fallback;
    static const unsigned offsets[N]={0,1,3,2}, rotations[N]={0,2,1,3};
    memset(rows,0,sizeof(rows));
    for (unsigned pass=0;pass<N;pass++)
        for (unsigned j=0;j<L;j++){
            unsigned i=pass%2 ? L-1-j : j;
            for (unsigned t=0;t<N;t++)
                trial(i,(i+rotations[pass]+offsets[t])%N,pass,&rows[n++]);
        }
    CHECK(fallback==baseline);
    for (unsigned j=1;j<513;j++) test(pool,pool+j*P,P,false);
    printf("RAM2 %u %u %u\n",cases,n,DOSE);
    for (unsigned j=0;j<n;j++){
        struct row r=rows[j];
        printf("%u %u %u %u %u %llu %llu %ld %ld %ld %ld\n",
               r.pass,r.i,layouts[r.i].pages,layouts[r.i].gap,r.k,
               (unsigned long long)r.wall,(unsigned long long)r.cpu,
               r.minor,r.major,r.vol,r.inv);
    }
    CHECK(puts("RAM2 DONE")>=0 && !fflush(stdout));
    return 0;
}
