// SPDX-License-Identifier: GPL-2.0-only
/* Isolated RAM fixture. No MD device. Reference from Linux 6.12.119 lib/string.c. */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <time.h>

#define REQUIRE(x) do { if(!(x)) { fprintf(stderr,"failure %d\n",__LINE__); exit(1); } } while(0)
#define FN __attribute__((noinline,noclone))
typedef uint32_t word __attribute__((may_alias));
typedef int (*predicate)(const void *,const void *,size_t);
enum { P=4096, MAXP=16 };
FN int reference(const void *cs,const void *ct,size_t count)
{
    const unsigned char *su1,*su2;
    int res=0;
    for(su1=cs,su2=ct;0<count;++su1,++su2,count--)
        if((res=*su1-*su2)!=0)break;
    return res;
}

/* Return only inequality. Never use as a lexicographic comparator. */
static inline __attribute__((always_inline))
int unequal(const void *pa,const void *pb,size_t n,int group)
{
    if (((uintptr_t)pa|(uintptr_t)pb)&3) return reference(pa,pb,n)!=0;
    const word *a=pa,*b=pb;
    if(group) while(n>=16) {
        word x=(a[0]^b[0])|(a[1]^b[1])|(a[2]^b[2])|(a[3]^b[3]);
        if(x) return 1;
        a+=4; b+=4; n-=16;
    }
    while(n>=4) {
        if(*a++!=*b++) return 1;
        n-=4;
    }
    return n && reference(a,b,n);
}
FN int single(const void *a,const void *b,size_t n) {return unequal(a,b,n,0);}
FN int four(const void *a,const void *b,size_t n) {return unequal(a,b,n,1);}
#include "comparators.h"
static predicate methods[]={reference,single,four,bitmap ARM_METHOD};
enum { COUNT=sizeof(methods)/sizeof(methods[0]) };
static unsigned char x[MAXP*P] __attribute__((aligned(P)));
static unsigned char y[MAXP*P] __attribute__((aligned(P)));
static unsigned tests;
static void check(const void *a,const void *b,size_t n,int different)
{
    for(int k=0;k<COUNT;k++) REQUIRE((methods[k](a,b,n)!=0)==different);
    tests++;
}
static void test(void)
{
    REQUIRE(sysconf(_SC_PAGESIZE)==P);
    for(int i=0;i<MAXP*P;i++) x[i]=y[i]=(unsigned char)(i*97u+i/256u);
    for(int i=0;i<P;i++) {
        y[i]^=1u<<(i%8);
        check(x,y,P,1);
        check(y,x,P,1);
        check(x,y,i,0);
        check(x,y,i+1,1);
        y[i]=x[i];
    }
    y[0]^=1; y[4]^=1; check(x,y,P,1); y[4]^=1; y[0]^=1;
    /* Every length ends precisely at an inaccessible guard page. */
    unsigned char *m=mmap(NULL,4*P,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    REQUIRE(m!=MAP_FAILED);
    REQUIRE(!mprotect(m+P,P,PROT_NONE) && !mprotect(m+3*P,P,PROT_NONE));
    for(int n=0;n<=P;n++) {
        unsigned char *a=m+P-n,*b=m+3*P-n;
        check(a,b,n,0);
        if(n) {
            b[n-1]=1; check(a,b,n,1); b[n-1]=0;
            b[0]=1; check(a,b,n,1); b[0]=0;
        }
    }
    REQUIRE(!munmap(m,4*P));
    for(int i=0;i<4;i++) for(int j=0;j<4;j++) {
        unsigned char *a=x+i,*b=y+j;
        memcpy(b,a,P+1);
        for(int n=1;n<=P;n++) {
            b[n]^=1; check(a,b,n,0); b[n]^=1;
            b[n-1]^=1; check(a,b,n,1); b[n-1]^=1;
        }
    }
    printf("predicates %u\n",tests);
}

#ifdef EXTRACTED_MD
#include "decision.h"
#endif

static uint64_t ns(void) {
    struct timespec t;
    REQUIRE(!clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t));
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static void bench(void) {
    memcpy(y,x,sizeof(x));
    for(int j=0;j<2*COUNT;j++) {
        int k=j<COUNT?j:2*COUNT-1-j;
        predicate volatile f=methods[k];
        uint64_t start=ns();
        for(int unit=0;unit<64;unit++)
            for(int i=MAXP-1;i>=0;i--) REQUIRE(!f(x+i*P,y+i*P,P));
        printf("method %d cpu_ns_4MiB %llu\n",k,(unsigned long long)(ns()-start));
    }
}

int main(int argc,char **argv)
{
    if(argc==1) {
        test();
#ifdef EXTRACTED_MD
        decision_test();
#endif
        bench();
        return 0;
    }
    REQUIRE(argc==4);
    int k=atoi(argv[1]), n=atoi(argv[2]), pos=atoi(argv[3]);
    REQUIRE(k>=0 && k<COUNT && n>=0 && n<=P && pos>=-1 && pos<n);
    if(pos>=0)y[pos]=1;
    predicate volatile f=methods[k];
    for(int rep=0;rep<2;rep++) {
        __asm__ volatile(".global cost_first\ncost_first:":::"memory");
        int difference=f(x,y,n);
        __asm__ volatile(".global cost_last\ncost_last:" : "+r"(difference)::"memory");
        REQUIRE((difference!=0)==(pos>=0));
    }
    return 0;
}
