// SPDX-License-Identifier: GPL-2.0-only
// ASYM-01. No sockets or filesystem. ELF from the pinned kernel copy routine.
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>

#ifdef KERNEL_ARM
extern void *rx_memcpy(void *,const void *,size_t);
#define ENGINE "linux-arm"
#else
#define rx_memcpy memcpy
#define ENGINE "host-libc"
#endif
#define REQUIRE(x) do { if (!(x)) { fprintf(stderr,"VETO %u\n",__LINE__); exit(2); } } while (0)
enum { PAGE=4096, BYTES=256*1024, MSS=1448, PREFIX=132, SLOT=1824,
       COUNT=(BYTES+PREFIX+MSS-1)/MSS, REPEAT=64, GUARD=PAGE, LIMIT=300 };
typedef unsigned long long ull;
typedef unsigned char byte;
static _Alignas(PAGE) byte cells[COUNT][SLOT], cache[BYTES+2*GUARD],
                            flat[BYTES+2*GUARD], gold[BYTES];
struct part { byte *dst; const byte *src; size_t len; };
static struct part plan[LIMIT];
enum shape { RX, MATCH, LIN, PAGES };
struct mode { const char *name; enum shape shape; unsigned head, skip, dst; };
static const struct mode modes[]={
    {"rpc",RX,100,PREFIX,0}, {"xdr128",RX,100,PREFIX,128},
    {"rpc112",RX,100,116,0}, {"xdr112",RX,100,116,112},
    {"continuous",RX,100,0,0},
    {"m0",RX,96,PREFIX,0}, {"m8",RX,104,PREFIX,0},
    {"m12",RX,108,PREFIX,0}, {"m16",RX,112,PREFIX,0},
    {"m20",RX,116,PREFIX,0}, {"m24",RX,120,PREFIX,0},
    {"m28",RX,124,PREFIX,0}, {"half",RX,102,PREFIX,0},
    {"matched",MATCH,100,PREFIX,0}, {"packed",LIN,0,PREFIX,0},
    {"pages112",PAGES,112,0,0}, {"xdrpages",PAGES,128,0,0}, {"pages",PAGES,0,0,0}
};

static ull ns(clockid_t id) {
    struct timespec t;
    REQUIRE(!clock_gettime(id,&t));
    return (ull)t.tv_sec*1000000000+t.tv_nsec;
}

static unsigned prepare(struct mode m) {
    unsigned used=0, n=0;
    memset(cache,0xa5,sizeof cache);
    memset(cells,0x39,sizeof cells);
    memset(flat,0x39,sizeof flat);
    unsigned bias=m.shape==PAGES ? m.head : 0;
    memcpy(flat+GUARD+bias,gold,BYTES);
    while (used<BYTES) {
        unsigned pos=m.skip+used, frame=pos/MSS, in=pos%MSS;
        unsigned to=m.dst+used, len=PAGE-to%PAGE;
        if (m.shape!=PAGES && len>MSS-in) len=MSS-in;
        if (len>BYTES-used) len=BYTES-used;
        byte *src=flat+GUARD+bias+used;
        if (m.shape==PAGES && len>PAGE-(used+bias)%PAGE) len=PAGE-(used+bias)%PAGE;
        if (m.shape==RX || m.shape==MATCH) {
            unsigned off=m.shape==MATCH ? 96+(used+2048-in)%32 : m.head;
            REQUIRE(frame<COUNT && off>=32 && off+in+len+128<=SLOT);
            src=cells[frame]+off+in;
            memcpy(src,gold+used,len);
        }
        REQUIRE(n<LIMIT && len && to+len<=BYTES+GUARD-128);
        plan[n++]=(struct part){cache+GUARD+to,src,len};
        used+=len;
    }
    return n;
}

static void copies(unsigned n) {
    for (unsigned j=0;j<n;j++)
        rx_memcpy(plan[j].dst,plan[j].src,plan[j].len);
}
static void check(struct mode m) {
    size_t i=0;
    for (;i<GUARD+m.dst;i++) REQUIRE(cache[i]==0xa5);
    REQUIRE(!memcmp(cache+i,gold,BYTES));
    for (i+=BYTES;i<sizeof cache;i++) REQUIRE(cache[i]==0xa5);
}
static void run(struct mode m) {
    unsigned n=prepare(m), same=0, word=0, aligned=0;
    for (unsigned j=0;j<n;j++) {
        uintptr_t s=(uintptr_t)plan[j].src,d=(uintptr_t)plan[j].dst;
        same+=(s%32==d%32);
        aligned+=((d|s)%32==0);
        word+=((d|s)%4==0);
    }
    copies(n);
    check(m);
    memset(cache,0xa5,sizeof cache);
    struct rusage a,b;
    REQUIRE(getrusage(RUSAGE_SELF,&a)==0);
    ull wall=ns(CLOCK_MONOTONIC),cpu=ns(CLOCK_PROCESS_CPUTIME_ID);
    for (unsigned r=0;r<REPEAT;r++) {
        copies(n);
        __asm__ volatile("":::"memory");
    }
    cpu=ns(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    wall=ns(CLOCK_MONOTONIC)-wall;
    REQUIRE(getrusage(RUSAGE_SELF,&b)==0);
#ifdef NEGATIVE_CONTROL
    cache[GUARD+BYTES-1]^=1;
#endif
    check(m);
    REQUIRE(cpu>0 && wall>0 && b.ru_majflt==a.ru_majflt);
    printf("%s %u %u %u %u %llu %llu %ld %ld %ld\n",m.name,n,word,same,aligned,
           cpu,wall,b.ru_minflt-a.ru_minflt,b.ru_nvcsw-a.ru_nvcsw,b.ru_nivcsw-a.ru_nivcsw);
}
int main(void) {
    alarm(30);
    uint32_t v=0x5e1cb;
    for (size_t i=0;i<BYTES;i++) {
        v^=v<<13;v^=v>>17;v^=v<<5;gold[i]=(byte)(v>>24);
    }
    (void)ns(CLOCK_MONOTONIC); (void)ns(CLOCK_PROCESS_CPUTIME_ID);
    printf("RXCOPY2 %s %u %u\n",ENGINE,BYTES,REPEAT);
    unsigned count=sizeof modes/sizeof *modes;
    for (unsigned i=0;i<count;i++) run(modes[i]);
    for (unsigned i=count;i>0;i--) run(modes[i-1]);
    puts("DONE");
    REQUIRE(!fflush(stdout));
    return 0;
}
