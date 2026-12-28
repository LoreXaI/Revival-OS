/* SPDX-License-Identifier: GPL-3.0-or-later */
/* PID 1 on an isolated VersatilePB. The second SCSI device is an empty fixture. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { dprintf(1,"M4 FAIL %d %d\n",__LINE__,errno); reboot(RB_AUTOBOOT); _exit(1); } } while (0)
typedef long long ns;
enum { M=1<<20, B=M/8, MAX=128, CAP=60 };
static const char *names[]={"/data/hot","/data/scan","/data/write"};
static const int sizes[]={24,128,8};
static uint32_t expected[B/4],got[B/4];
static unsigned char vec[MAX*M/4096];

struct snap {
    ns mono;
    char cpu[128], block[512], mem[4096];
    int pages[3];
};
struct record {
    struct snap pre, post;
    char policy;
    int file, offset, volume, trial, syncs;
    ns dt[MAX], start, end, cpu, last_io;
};
static struct record logbook[CAP];
static int count;

static ns stamp(clockid_t id) {
    struct timespec t;
    CHECK(clock_gettime(id,&t)==0);
    return (ns)t.tv_sec*1000000000+t.tv_nsec;
}
static void sample(const char *file,char *buf,size_t cap,int first) {
    int fd=open(file,O_RDONLY);
    CHECK(fd>=0);
    ssize_t n=read(fd,buf,cap-1);
    CHECK(n>0 && (first || (size_t)n<cap-1));
    CHECK(close(fd)==0);
    buf[n]=0;
    if (first) {
        char *p=strchr(buf,'\n');
        CHECK(p);
        p[1]=0;
    }
}
static int pages(int f) {
    int fd=open(names[f],O_RDONLY);
    CHECK(fd>=0);
    int len=sizes[f]*M;
    struct stat s;
    CHECK(!fstat(fd,&s) && s.st_size==len);
    void *p=mmap(NULL,len,PROT_NONE,MAP_SHARED,fd,0);
    CHECK(p!=MAP_FAILED && !mincore(p,len,vec));
    int n=0;
    for (int i=0;i<len/4096;i++) n+=vec[i]&1;
    CHECK(!munmap(p,len) && !close(fd));
    return n;
}
static void snap(struct snap *s) {
    s->mono=stamp(CLOCK_MONOTONIC);
    sample("/proc/stat",s->cpu,sizeof(s->cpu),1);
    sample("/sys/block/sdb/stat",s->block,sizeof(s->block),0);
    sample("/proc/meminfo",s->mem,sizeof(s->mem),0);
    for (int i=0;i<3;i++) s->pages[i]=pages(i);
}
static void evict(int f) {
    int fd=open(names[f],O_RDONLY);
    CHECK(fd>=0 && !posix_fadvise(fd,0,0,POSIX_FADV_DONTNEED) && !close(fd));
    for (int i=0;i<4 && pages(f);i++) {
        usleep(10000);
        fd=open(names[f],O_RDONLY);
        CHECK(fd>=0 && !posix_fadvise(fd,0,0,POSIX_FADV_DONTNEED) && !close(fd));
    }
    CHECK(!pages(f));
}
static void block(int fd,int f,int index,int epoch,int writing) {
    expected[0]=f;
    expected[1]=index;
    expected[2]=epoch;
    if (writing) {
        CHECK(write(fd,expected,B)==B);
    } else {
        CHECK(read(fd,got,B)==B && !memcmp(got,expected,B));
    }
}
static void phase(int trial,char policy,int f,int off,int volume,int epoch) {
    int wr=policy=='A'||policy=='B';
    CHECK(count<CAP && volume<=MAX && volume+off<=sizes[f]);
    struct record *r=&logbook[count++];
    r->trial=trial;
    r->policy=policy;
    r->file=f;
    r->offset=off;
    r->volume=volume;
    snap(&r->pre);
    ns cpu=stamp(CLOCK_PROCESS_CPUTIME_ID);
    ns t=r->start=stamp(CLOCK_MONOTONIC);
    int fd=open(names[f],wr?O_WRONLY:O_RDONLY);
    CHECK(fd>=0 && lseek(fd,off*M,SEEK_SET)==off*M);
    if (policy=='S') CHECK(!posix_fadvise(fd,0,0,POSIX_FADV_SEQUENTIAL));
    if (policy=='R') CHECK(!posix_fadvise(fd,0,0,POSIX_FADV_NOREUSE));
    for(int i=0;i<volume;i++) {
        for(int j=0;j<M/B;j++) block(fd,f,(off+i)*(M/B)+j,epoch,wr);
        if(policy=='D') CHECK(!posix_fadvise(fd,i*M,M,POSIX_FADV_DONTNEED));
        if(i==volume-1) r->last_io=stamp(CLOCK_MONOTONIC);
        if(wr && (policy=='A'||i==volume-1)) {
            CHECK(!fdatasync(fd));
            r->syncs++;
        }
        ns now=stamp(CLOCK_MONOTONIC);
        r->dt[i]=now-t;
        t=now;
    }
    CHECK(!close(fd));
    r->end=stamp(CLOCK_MONOTONIC);
    r->cpu=stamp(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    snap(&r->post);
}
static void print_snap(struct snap *s) {
    printf("M4 EDGE %lld %d %d %d\n%s%s%s",s->mono,s->pages[0],s->pages[1],s->pages[2],s->cpu,s->block,s->mem);
}
int main(void) {
    if(getpid()!=1) return 1;
    struct utsname u;
    CHECK(!uname(&u) && !strcmp(u.release,"6.12.119-arm926-md-lab") && !strncmp(u.machine,"armv5",5));
    CHECK(sysconf(_SC_PAGESIZE)==4096);
    CHECK(!mount("proc","/proc","proc",0,NULL));
    CHECK(!mount("sysfs","/sys","sysfs",0,NULL));
    CHECK(!mount("/dev/sdb","/data","ext4",MS_NOATIME,"noinit_itable"));
    memset(logbook,0,sizeof(logbook));
    for(unsigned i=0;i<B/4;i++) expected[i]=(i*2654435761u)^0xa5a5a5a5u;
    for(int f=0;f<3;f++) {
        int fd=open(names[f],O_CREAT|O_EXCL|O_WRONLY,0600);
        CHECK(fd>=0);
        for(int i=0;i<sizes[f]*M/B;i++) block(fd,f,i,0,1);
        CHECK(!fsync(fd) && !close(fd));
    }
    int dir=open("/data",O_RDONLY|O_DIRECTORY);
    CHECK(dir>=0 && !syncfs(dir) && !close(dir));
    printf("M4 BOOT %s %s\n",u.release,u.machine);
    fflush(stdout);
    for(int i=0;i<8;i++) {
        for(int f=0;f<3;f++) evict(f);
        phase(i,'N',0,0,24,0);
        phase(i,'N',0,0,24,0);
        phase(i,"NSRDDRSN"[i],1,0,128,0);
        phase(i,'N',0,0,24,0);
        phase(i,'N',1,120,8,0);
    }
    for(int i=0;i<4;i++) {
        evict(2);
        phase(i,"ABBA"[i],2,0,8,i+1);
        evict(2);
        phase(i,'V',2,0,8,i+1);
    }
    for(int f=0;f<3;f++) evict(f);
    struct snap end={0};
    snap(&end);
    CHECK(!umount("/data"));
    for(int i=0;i<count;i++) {
        struct record *r=&logbook[i];
        printf("M4 ROW %d %c %d %d %d %d %lld %lld %lld %lld\n",r->trial,r->policy,r->file,r->offset,r->volume,r->syncs,r->start,r->end,r->cpu,r->last_io);
        printf("M4 STEP");
        for(int j=0;j<r->volume;j++) printf(" %lld",r->dt[j]);
        putchar('\n');
        print_snap(&r->pre);
        print_snap(&r->post);
    }
    print_snap(&end);
    puts("M4 CLOSED");
    fflush(stdout);
    reboot(RB_AUTOBOOT);
    return 1;
}
