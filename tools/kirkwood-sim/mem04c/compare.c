// SPDX-License-Identifier: GPL-3.0-or-later
/* No input files or network. Default build is only a userspace test. */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#ifdef MC_INIT
#include <sys/reboot.h>
#include <sys/utsname.h>
#endif

enum { P=4096, M=256*P, REPS=6, LIMIT=96 };
static unsigned char data[3*M+4*P] __attribute__((aligned(4096)));
static struct trial { int kind,gap,offset,kib,stride,span; } cases[LIMIT];
static int n;
#define REQUIRE(x) do { if(!(x)) { puts("COMPARE ERROR"); fflush(stdout); exit(1); } } while(0)

static uint64_t stamp(clockid_t clock) {
    struct timespec ts;
    REQUIRE(!clock_gettime(clock,&ts));
    return (uint64_t)ts.tv_sec*1000000000+ts.tv_nsec;
}
static __attribute__((noinline)) int words(const void *pa,const void *pb,size_t len) {
    const unsigned char *a=pa,*b=pb;
    for(size_t i=0;i<len;i+=4) {
        uint32_t x,y;
        memcpy(&x,a+i,4);
        memcpy(&y,b+i,4);
        if(x!=y) return 1;
    }
    return 0;
}
static __attribute__((noinline)) int bytes_equal(const void *pa,const void *pb,size_t len) {
    const volatile unsigned char *a=pa,*b=pb;
    for(size_t i=0;i<len;i++) if(a[i]!=b[i])return 1;
    return 0;
}
static void add(int kind,int gap,int offset,int kib,int stride,int span) {
    REQUIRE(n<LIMIT && gap>=span && gap+offset+span<=(int)sizeof(data));
    REQUIRE(span%(kib*1024)==0 && M%span==0);
    for(int i=0;i<n;i++) {
        struct trial r=cases[i];
        if(kind==r.kind && gap==r.gap && offset==r.offset && kib==r.kib &&
           stride==r.stride && span==r.span) return;
    }
    cases[n++]=(struct trial){kind,gap,offset,kib,stride,span};
}
static void design(void) {
    for(int kind=0;kind<=1;kind++) for(int gap=M;gap<=M+P;gap+=P){
        const int steps[]={4,16,64,128,256,512,1024};
        for(int i=0;i<7;i++) add(kind,gap,0,steps[i],1,M);
        add(kind,gap,0,4,17,M);
        add(kind,gap,0,4,255,M);
        add(kind,gap,0,4,1,P);
    }
    const int gaps[]={-P,1,4,64,2048,P+1,2*P,16*P,128*P,M,M+P};
    for(int i=0;i<11;i++) add(0,M+gaps[i],0,128,1,M/2);
    for(int i=32;i<=512;i*=2) for(int j=0;j<=1;j++)
        add(0,(i+j)*P,0,128,1,32*P);
    for(int gap=M;gap<=M+P;gap+=P) {
        add(2,gap,0,4,1,P);
        add(2,gap,0,4,1,M);
        add(2,gap,0,128,1,M);
        add(0,gap,0,128,1,M/2);
        add(0,gap,1,128,1,M);
        add(0,gap,64,128,1,M);
        add(0,gap,P-1,128,1,M);
    }
}
static void run(int round,int index) {
    struct trial r=cases[index];
    int (*volatile equal)(const void *,const void *,size_t)=r.kind==2?bytes_equal:(r.kind?words:memcmp);
    unsigned char *a=data+r.offset,*b=a+r.gap;
    int len=r.kib*1024, chunks=r.span/len;
    for(int i=0;i<r.span;i++) a[i]=(i*67u+(unsigned)i/4096u)&255;
    memcpy(b,a,r.span);
    for(int i=0;i<=len-1;i+=len-1) {
        b[i]^=1;
        REQUIRE(equal(a,b,len)!=0);
        b[i]^=1;
    }
    uint64_t cpu[REPS],wall[REPS];
    for(int j=0;j<REPS;j++) {
        uint64_t c=stamp(CLOCK_PROCESS_CPUTIME_ID),t=stamp(CLOCK_MONOTONIC);
        for(int i=0;i<M/len;i++) {
            int k=((i*r.stride)%chunks)*len;
            REQUIRE(equal(a+k,b+k,len)==0);
        }
        wall[j]=stamp(CLOCK_MONOTONIC)-t;
        cpu[j]=stamp(CLOCK_PROCESS_CPUTIME_ID)-c;
    }
    printf("CMP %d %d %d %d %d %d %d %d",round,index,r.kind,r.gap,r.offset,r.kib,r.stride,r.span);
    for(int i=0;i<REPS;i++)printf(" %llu %llu",(unsigned long long)cpu[i],(unsigned long long)wall[i]);
    puts("");
}
int main(void) {
    REQUIRE(sysconf(_SC_PAGESIZE)==P);
#ifdef MC_INIT
    if(getpid()==1) {
        struct utsname u;
        REQUIRE(!uname(&u) && !strcmp(u.release,"6.12.119-arm926-md-lab"));
    }
#endif
    design();
    for(int i=0;i<n;i++) run(0,i);
    for(int i=n-1;i>=0;i--) run(1,i);
    puts("CMP DONE");
    fflush(stdout);
#ifdef MC_INIT
    if(getpid()==1)reboot(RB_AUTOBOOT);
#endif
    return 0;
}
