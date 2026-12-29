/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Isolated upper opportunity, no protocol, kernel path, crypto or key. */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
enum { SIZE=122912, GATHER=122816 };
static uint8_t sample[GATHER];
static uint64_t stamp(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t)) abort();
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static inline void observe(void *p) {
    __asm__ volatile(""::"r"(p):"memory");
}
static void run(int round,int mode, unsigned loops, uint8_t *stable) {
    uintptr_t last=0;
    unsigned reused=0;
    const uint64_t begin=stamp();
    for(unsigned i=0;i<loops;++i) {
        uint8_t *p=(mode==1||mode==3)?malloc(SIZE):stable;
        if(!p)abort();
        reused+=(uintptr_t)p==last;
        last=(uintptr_t)p;
        if(mode==4)memcpy(p+96,sample,GATHER);
        observe(p);
        if(mode==2||mode==3)explicit_bzero(p,SIZE);
        observe(p);
        if(mode==1||mode==3)free(p);
    }
    const uint64_t dt=stamp()-begin;
    if(mode==4 && memcmp(stable+96,sample,GATHER))abort();
    printf("%d,%d,%u,%u,%llu\n",round,mode,loops,reused,(unsigned long long)dt);
}
int main(void) {
    uint8_t *base=malloc(SIZE);
    if(!base)return 1;
    memset(base,0,SIZE);
    memset(sample,0x55,GATHER);
    puts("round,mode,count,same_address,cpu_ns");
    for(int round=0;round<=8;++round) {
        for(int i=0;i<5;++i){
            int mode=(round&1)?i:4-i;
            run(round,mode,mode<2?32768:256,base);
        }
    }
    free(base);
    return 0;
}
