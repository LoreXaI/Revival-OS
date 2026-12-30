#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#define M 1048576u
#ifndef STEP
#define STEP 65536u
#endif
#define DOSE (8*M)
static unsigned char ref[DOSE], buf[DOSE];
static unsigned long long dt[DOSE/STEP];
static void fail(const char *m) { perror(m); exit(1); }
static void load(int fd, unsigned char *p, size_t n) {
    while(n) {
        ssize_t r=read(fd,p,n);
        if(r<0 && errno==EINTR) continue;
        if(r<=0) fail("short");
        p+=r; n-=r;
    }
}
static unsigned long long ns(clockid_t id) {
    struct timespec t;
    if(clock_gettime(id,&t)) fail("clock");
    return t.tv_sec*1000000000ULL+t.tv_nsec;
}
static void snap(const char *file,const char *prefix,char *line,size_t cap) {
    FILE *f=fopen(file,"r");
    if(!f) fail(file);
    while(fgets(line,cap,f)) {
        if(strncmp(line,prefix,strlen(prefix))==0) { fclose(f); return; }
    }
    fail(prefix);
}
struct edge {
    char cpu[256],rpc[512],member[2][256],ao[256],mr[512],mi[512];
};
static void get(struct edge *e,int ending) {
    if(ending) snap("/proc/stat","cpu ",e->cpu,sizeof(e->cpu));
    snap("/proc/net/rpc/nfsd","proc3 ",e->rpc,sizeof(e->rpc));
    snap("/sys/block/md0/stat","",e->ao,sizeof(e->ao));
    snap("/sys/block/sdb/stat","",e->member[0],256);
    snap("/sys/block/sdc/stat","",e->member[1],256);
    snap("/proc/meminfo","MemAvailable:",e->mr,512);
    snap("/proc/net/rpc/nfsd","io ",e->mi,512);
    if(!ending) snap("/proc/stat","cpu ",e->cpu,sizeof(e->cpu));
}
static void show(struct edge *e) {
    printf("CPU %sRPC %sMD %sB %sC %sMEM %sIO %s",e->cpu,e->rpc,e->ao,e->member[0],e->member[1],e->mr,e->mi);
}
int main(int argc,char **argv) {
    struct edge a,z;
    if(argc!=3) return 2;
    if(access("/mnt/guest.sh",R_OK)) fail("fixture");
    int in=open("/mnt/payload",O_RDONLY);
    if(in<0) fail("reference");
    load(in,ref,DOSE);
    close(in);
    memset(buf,0x55,sizeof(buf));
    int fd=open(argv[1],O_RDONLY);
    if(fd<0) fail("file");
    if(!strcmp(argv[2],"stream")) {
        get(&a,0);
        unsigned long long p0=ns(CLOCK_PROCESS_CPUTIME_ID),t=ns(CLOCK_MONOTONIC),t0=t, samples[33];
        for(unsigned j=0;j<33;j++) {
            for(unsigned i=0;i<DOSE/STEP;i++) load(fd,buf+i*STEP,STEP);
            if(memcmp(ref,buf,DOSE)) fail("stream data");
            unsigned long long next=ns(CLOCK_MONOTONIC);
            samples[j]=next-t;
            t=next;
        }
        unsigned long long p1=ns(CLOCK_PROCESS_CPUTIME_ID);
        get(&z,1);
        if(read(fd,buf,1)!=0 || close(fd)) fail("stream EOF");
        printf("DOSE stream %u %llu %llu\n",33*DOSE,t-t0,p1-p0);
        show(&a);show(&z);
        printf("GAPS");
        for(unsigned i=0;i<33;i++) printf(" %llu",samples[i]);
        puts("\nEND-DOSE");
        return 0;
    }
    int seq=!strcmp(argv[2],"seq");
    if(seq && posix_fadvise(fd,0,0,POSIX_FADV_SEQUENTIAL)) fail("sequential");
    if((seq || !strcmp(argv[2],"hot")) && posix_fadvise(fd,0,0,POSIX_FADV_DONTNEED)) fail("fadvise");
    get(&a,0);
    unsigned long long p0=ns(CLOCK_PROCESS_CPUTIME_ID),t=ns(CLOCK_MONOTONIC),t0=t;
    for(unsigned i=0;i<DOSE/STEP;i++) {
        load(fd,buf+i*STEP,STEP);
        unsigned long long next=ns(CLOCK_MONOTONIC);
        dt[i]=next-t;
        t=next;
    }
    unsigned long long p1=ns(CLOCK_PROCESS_CPUTIME_ID);
    get(&z,1);
    if(memcmp(ref,buf,DOSE)) fail("payload");
    if(read(fd,buf,1)!=0 || pread(fd,buf,STEP,DOSE-3843)!=3843 || memcmp(buf,ref+DOSE-3843,3843)) fail("EOF");
    if(close(fd)) fail("close");
    printf("DOSE %s %u %llu %llu\n",argv[2],DOSE,t-t0,p1-p0);
    show(&a);show(&z);
    printf("GAPS");
    for(unsigned i=0;i<DOSE/STEP;i++) printf(" %llu",dt[i]);
    puts("\nEND-DOSE");
    return 0;
}
