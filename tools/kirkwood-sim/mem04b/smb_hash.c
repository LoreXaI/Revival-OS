/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Independent maintenance stream in the disposable ARM guest. */
#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include <nettle/sha2.h>

#define CHECK(x) do { if(!(x)) exit(2); } while (0)
typedef unsigned long long ull;

static ull now(clockid_t id) {
    struct timespec t;
    CHECK(clock_gettime(id, &t)==0);
    return t.tv_sec*1000000000ULL+t.tv_nsec;
}

static ull bytes(int fd) {
    char text[64];
    int n=pread(fd,text,sizeof text-1,0);
    CHECK(n>0);
    text[n]=0;
    return strtoull(text,NULL,10);
}

int main(void) {
    void *lib=dlopen("libnettle.so.8",RTLD_NOW);
    CHECK(lib);
    __typeof__(&sha256_init) init=dlsym(lib,"nettle_sha256_init");
    __typeof__(&sha256_update) update=dlsym(lib,"nettle_sha256_update");
    __typeof__(&sha256_digest) digest=dlsym(lib,"nettle_sha256_digest");
    CHECK(init && update && digest);
    int rx=open("/sys/class/net/eth0/statistics/rx_bytes",O_RDONLY);
    int tx=open("/sys/class/net/eth0/statistics/tx_bytes",O_RDONLY);
    CHECK(rx>=0 && tx>=0);
    static unsigned char block[16384];
    struct sha256_ctx ctx;
    init(&ctx);
    ull rx0=bytes(rx),tx0=bytes(tx);
    ull start=now(CLOCK_MONOTONIC),cpu=now(CLOCK_PROCESS_CPUTIME_ID),prior=0;
    printf("BASE %llu %llu %llu\n",start,rx0,tx0);
    CHECK(fflush(stdout)==0);
    unsigned tick=150;
    for (unsigned i=0;i<2048;i++) {
        block[0]=i&255;
        block[1]=i>>8;
        update(&ctx,sizeof block,block);
        ull t=now(CLOCK_MONOTONIC)-start;
        while(tick<=950 && t>tick*1000000ULL) {
            ull r=bytes(rx),s=bytes(tx);
            printf("EDGE %u %u %llu %llu %llu %llu %llu %llu\n",tick,i,prior,t,r,s,
                   now(CLOCK_PROCESS_CPUTIME_ID)-cpu,now(CLOCK_MONOTONIC)-start);
            tick+=100;
        }
        prior=t;
    }
    unsigned char hash[32];
    digest(&ctx,sizeof hash,hash);
    printf("FINAL %llu %llu ",now(CLOCK_MONOTONIC)-start,now(CLOCK_PROCESS_CPUTIME_ID)-cpu);
    for (unsigned i=0;i<32;i++) printf("%02x",hash[i]);
    puts("");
    return 0;
}
