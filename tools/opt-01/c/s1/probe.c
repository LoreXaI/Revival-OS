/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Test fixture only. Public synthetic inputs. */
#include "tx.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "format.h"
static _Alignas(32) unsigned char dst[BATCH+64];
static unsigned char in[48];
static unsigned tests, calls;
#define REQUIRE(c) do { if (!(c)) { fprintf(stderr, "failure line %d case %u\n", __LINE__, tests); exit(1); } } while(0)
#ifdef U
extern int abi_check(uint8_t *, uint32_t, uint32_t);
#endif
#ifdef COUNT
extern void *__real_memcpy(void *,const void *,size_t);
void *__wrap_memcpy(void *p,const void *q,size_t n)
{
    if(n == NONCE) ++calls;
    return __real_memcpy(p,q,n);
}
#endif

static __attribute__((noinline)) void prepare(uint8_t *p,const uint8_t *nonce,uint32_t start,unsigned bytes)
{
    counters(p,nonce,start,bytes);
}

static void trial(unsigned n,unsigned align,unsigned b,uint32_t first)
{
    REQUIRE(n<=BATCH && !(n%16) && !(b%4) && (uint64_t)first+n/16 <= UINT32_MAX+1ULL);
    memset(dst,0x55,n+64);
    for(unsigned j=0;j<sizeof in;j++) in[j]=(unsigned char)(j*31+tests);
    prepare(dst+b,in+align,first,n);
    for(unsigned j=0;j<n+64;j++) {
        unsigned off=j-b,q=off%16;
        unsigned char expect=off>=n?0x55:q==0?3:q<12?in[align+q-1]:(first+off/16)>>(8*(15-q));
        REQUIRE(dst[j]==expect);
    }
    for(unsigned j=0;j<sizeof in;j++) REQUIRE(in[j]==(unsigned char)(j*31+tests));
#ifdef U
    REQUIRE(!abi_check(n?dst+b:NULL,first,n/16));
#endif
    ++tests;
}

static void layout(void)
{
    unsigned sizes[]={0,16,32,48,96,112,4096,122864,122880};
    unsigned starts[]={0,1,7680,524288};
    for(unsigned s=0;s<9;s++) for(unsigned a=0;a<8;a++)
    for(unsigned b=4;b<=32;b+=4) for(unsigned k=0;k<4;k++)
        trial(sizes[s],a,b,starts[k]);
    REQUIRE(tests==2304);
    unsigned blocks[]={0,1,2,7,8,15,16,17,255,256,257,511,512,513,7679,7680};
    unsigned edges[]={1,249,254,255,256,257,65534,65535,65536,16777215,16777216,524293};
    for(unsigned i=0;i<sizeof blocks/sizeof *blocks;i++) {
        for(unsigned j=0;j<sizeof edges/sizeof *edges;j++)
            trial(16*blocks[i],j%8,4+4*(i%8),edges[j]);
        if(blocks[i]) trial(16*blocks[i],3,4,UINT32_MAX-blocks[i]+1);
    }
    printf("layout,%u\n",tests);
}
static uint64_t now(void)
{
    struct timespec ts;
    REQUIRE(!clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&ts));
    return ts.tv_sec * 1000000000ULL + ts.tv_nsec;
}
static void get49(void)
{
    unsigned lots=0,blocks=0;
    calls=0;
    uint64_t start=now();
    for(unsigned req=0;req<49;req++) {
        unsigned left=1048576+80, first=0, used=BLOCK;
        in[0]=req;
        do {
            size_t n=left<BATCH-used?left:BATCH-used;
            size_t bytes=used+block_round(n);
            prepare(dst+32,in,first,bytes);
            asm volatile("" ::: "memory");
            first+=bytes/BLOCK;
            blocks+=bytes/BLOCK;
            lots++;
            left-=n;
            used=0;
        } while(left);
    }
    uint64_t end=now();
    REQUIRE(lots==441 && blocks==3211558);
#ifdef COUNT
#ifdef ORIGINAL
    REQUIRE(calls==blocks);
#else
    REQUIRE(calls==lots);
#endif
#endif
    printf("get49,%u,%u,%u,%llu\n",lots,blocks,calls,(unsigned long long)(end-start));
}
int main(int argc,char **argv)
{
    if(argc==1) layout();
    else if(argc==2 && !strcmp(argv[1],"time")) get49();
    else return 1;
    return 0;
}
