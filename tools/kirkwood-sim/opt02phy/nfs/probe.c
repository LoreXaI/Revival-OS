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
static void store(int fd,unsigned char *p,size_t n) {
    while(n) {
        ssize_t r=write(fd,p,n);
        if(r<0 && errno==EINTR) continue;
        if(r<=0) fail("short write");
        p+=r; n-=r;
    }
}
int main(int argc,char **argv){
    struct edge a,z;
    if(argc!=3 || access("/mnt/guest.sh",R_OK)) return 2;
    int wr=argv[2][0]=='W', odd=argv[2][1]=='X';
    unsigned skip=odd?4095:0, n=DOSE-skip-((wr && odd)?13:0);
    int in=open("/mnt/payload",O_RDONLY);
    if(in<0) fail("source");
    load(in,ref,DOSE);
    close(in);
    memset(buf,0x55,sizeof(buf));
    int fd=open(argv[1],wr?(O_CREAT|O_TRUNC|O_WRONLY):O_RDONLY,0644);
    if(fd<0) fail("open");
    if(!strcmp(argv[2],"RH") && posix_fadvise(fd,0,0,POSIX_FADV_DONTNEED)) fail("fadvise");
    if(lseek(fd,skip,SEEK_SET)!=(off_t)skip) fail("seek");
    get(&a,0);
    unsigned long long p0=ns(CLOCK_PROCESS_CPUTIME_ID),t=ns(CLOCK_MONOTONIC),t0=t;
    unsigned k=0;
    for(unsigned i=skip;i<n+skip;i+=STEP) {
        unsigned count=n+skip-i<STEP?n+skip-i:STEP;
        if(wr)store(fd,ref+i,count);else load(fd,buf+i,count);
        unsigned long long next=ns(CLOCK_MONOTONIC);
        dt[k++]=next-t;
        t=next;
    }
    if(wr && fsync(fd)) fail("fsync");
    unsigned long long end=ns(CLOCK_MONOTONIC),p1=ns(CLOCK_PROCESS_CPUTIME_ID);
    get(&z,1);
    if(!wr && (memcmp(ref+skip,buf+skip,n) || read(fd,buf,1)!=0 ||
       pread(fd,buf,STEP,DOSE-3843)!=3843 || memcmp(buf,ref+DOSE-3843,3843))) fail("integrity");
    if(close(fd)) fail("close");
    printf("RUN %s %u %llu %llu %llu %llu\n",argv[2],n,t0,t,end,p1-p0);
    show(&a);show(&z);
    printf("GAPS");
    for(unsigned i=0;i<k;i++) printf(" %llu",dt[i]);
    puts("\nEND-RUN");
    return 0;
}
