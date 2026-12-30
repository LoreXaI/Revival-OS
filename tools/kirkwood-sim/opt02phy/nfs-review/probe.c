#define _GNU_SOURCE
#include <sys/stat.h>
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
/* A counter sample encloses its own read interval; report only windows
 * wholly inside measured reader activity as evidence of server work. */
typedef unsigned long long tick;
struct stamp {
    tick before, after;
    char rpc[512];
};
static void sample(struct stamp *s) {
    s->before=ns(CLOCK_MONOTONIC);
    snap("/proc/net/rpc/nfsd","proc3 ",s->rpc,sizeof(s->rpc));
    s->after=ns(CLOCK_MONOTONIC);
}
int main(int argc,char **argv){
    struct edge a,z;
    static struct stamp stamps[9];
    static tick sync_start[8],sync_end[8];
    if(argc==2 && !strcmp(argv[1],"fifo") && !access("/mnt/guest.sh",R_OK)) return mkfifo("/tmp/nfs-gate",0600)!=0;
    if(argc!=3 || access("/mnt/guest.sh",R_OK)) return 2;
    int wr=!strcmp(argv[2],"WR");
    if(!wr && strcmp(argv[2],"RD")) return 2;
    int in=open("/mnt/payload",O_RDONLY);
    if(in<0) fail("source");
    load(in,ref,DOSE);
    close(in);
    memset(buf,0x55,sizeof(buf));
    int fd=open(argv[1],wr?(O_CREAT|O_EXCL|O_WRONLY):O_RDONLY,0644);
    if(fd<0) fail("open");
    /* Pair the two already provisioned clients before timing. */
    int gate=open("/tmp/nfs-gate",wr?O_WRONLY:O_RDONLY);
    if(gate<0 || close(gate)) fail("pair");
    get(&a,0);
    if(wr) sample(&stamps[0]);
    tick p0=ns(CLOCK_PROCESS_CPUTIME_ID),t=ns(CLOCK_MONOTONIC),t0=t;
    for(unsigned i=0;i<128;i++) {
        if(wr)store(fd,ref+i*STEP,STEP);else load(fd,buf+i*STEP,STEP);
        tick next=ns(CLOCK_MONOTONIC);
        dt[i]=next-t;
        t=next;
        if(wr && (i+1)%16==0) {
            unsigned k=i/16;
            sync_start[k]=next;
            if(fsync(fd)) fail("fsync");
            sync_end[k]=ns(CLOCK_MONOTONIC);
            sample(&stamps[k+1]);
            t=stamps[k+1].after;
        }
    }
    tick p1=ns(CLOCK_PROCESS_CPUTIME_ID);
    get(&z,1);
    if(!wr && (memcmp(ref,buf,DOSE) || read(fd,buf,1)!=0 ||
       pread(fd,buf,STEP,DOSE-3843)!=3843 || memcmp(buf,ref+DOSE-3843,3843))) fail("integrity");
    if(close(fd)) fail("close");
    printf("RUN %s %u %llu %llu %llu\n",argv[2],DOSE,t0,t,p1-p0);
    show(&a);show(&z);
    printf("GAPS");
    for(unsigned i=0;i<128;i++) printf(" %llu",dt[i]);
    if(wr) {
        for(unsigned j=0;j<8;j++) printf("\nSYNC %llu %llu",sync_start[j],sync_end[j]);
        putchar('\n');
        for(unsigned j=0;j<9;j++)
            printf("STAMP %llu %llu %s",stamps[j].before,stamps[j].after,stamps[j].rpc);
    }
    puts("\nEND-RUN");
    return 0;
}
