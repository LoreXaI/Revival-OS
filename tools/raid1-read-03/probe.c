#define _FILE_OFFSET_BITS 64
/* Only for guest.py in an isolated disposable ARM926 guest. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#define M (1u<<20)
#define PATH "/tmp/data/big"
#define DEVICE "/proc/revival_ra"
#define OK(x) do { if(!(x)) { fprintf(stderr,"FAIL line %d errno %d\n",__LINE__,errno);exit(1); } }while(0)
#include <time.h>
#include <sys/resource.h>
#define BEGIN (1024*M)
#define COUNT 32768
static unsigned buf[COUNT], ref[COUNT], times[6000], status[20];
static int ctl, fd;
static void fill(unsigned off)
{
    for (unsigned i=0; i<COUNT; i++)
        ref[i] = ((off/4+i)*2654435761u)^0x5aa5c39eu;
}
static ssize_t cmd(unsigned mode,int target)
{
    unsigned msg[2]={mode,target};
    return write(ctl,msg,8);
}
static void state(unsigned mode, unsigned kib)
{
    OK(read(ctl,status,sizeof(status))==sizeof(status) && status[0]==3 && status[1]==mode);
    printf("RA %u",kib);
    for(unsigned i=0;i<20;i++) printf(" %u",status[i]);
    puts("");
}
static unsigned long long us(void)
{
    struct timespec now;
    OK(clock_gettime(CLOCK_MONOTONIC,&now)==0);
    return 1000000ULL*now.tv_sec+now.tv_nsec/1000;
}
static int compare(const void *x,const void *y)
{
    unsigned a=*(const unsigned *)x, b=*(const unsigned *)y;
    return (a>b)-(a<b);
}
static void chunk(int f,unsigned offset,unsigned len)
{
    OK(pread(f,buf,len,offset)==(ssize_t)len);
    fill(offset);
    OK(memcmp(buf,ref,len)==0);
}
static void scan(int f,unsigned mode,unsigned kib,unsigned block)
{
    unsigned total=kib*1024, n=0, first=0;
    unsigned long long begin=us();
    OK(total>=M && total<=264*M && (block==65536 || block==131072));
    for(unsigned p=0; p<total;){
        unsigned request = block>total-p ? total-p : block;
        unsigned long long before=us();
        chunk(f,BEGIN+p,request);
        times[n++]=us()-before;
        p+=request;
        if(p==M) first=us()-begin;
        if(!(p%(16*M)) || p==117*M || p==116*M || p==118*M || p==total)
            state(mode,p/1024);
    }
    unsigned elapsed=us()-begin;
    qsort(times,n,sizeof(*times),compare);
    printf("TIME_US %u %u %u %u %u %u %u\n", n,elapsed,first,times[(n-1)/2],
           times[(n*95-1)/100],times[(n*99-1)/100],times[n-1]);
}
static void span(unsigned start,unsigned end)
{
    for(unsigned i=start*M;i<end*M;i+=sizeof(buf))
        chunk(fd,BEGIN+i,sizeof(buf));
    state(4,end*1024);
}

static void edges(void)
{
    unsigned g, small;
    int w,other;
    OK(open(DEVICE,O_RDWR)<0 && errno==EBUSY);
    OK(cmd(2,fd)<0 && cmd(4,ctl)<0 && cmd(512,0)<0);
    OK(cmd(4,fd)==8 && cmd(3,fd)<0 && errno==EBUSY);
    span(0,24);
    OK(status[3] && status[9] && status[3]>status[9]);
    g=status[3]; small=status[9];
    OK(cmd(256,0)==8);
    span(24,30);
    OK(status[3]>g && status[3]-g==status[9]-small);
    OK(cmd(128,0)==8);
    g=status[3];
    span(30,34);
    OK(status[3]==g);
    OK(cmd(512,0)==8);
    span(34,54);
    OK(status[3]>g);
    g=status[3];
    other=open(PATH,O_RDONLY);
    OK(other>=0);
    chunk(other,BEGIN+200*M,sizeof(buf));
    span(54,56);
    OK(status[7] && status[13] && g==status[3] && !close(other));
    sleep(2);
    span(56,76);
    OK(status[3]>g);
    g=status[3];
    w=open(PATH,O_WRONLY);
    OK(w>=0 && !ftruncate(w,BEGIN+256*M));
    span(76,80);
    OK(status[3]==g && !close(w));
    span(116,124);
    OK(g==status[3]);
    span(124,138);
    OK(status[3]>g);
    g=status[3];
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_RANDOM));
    span(138,158);
    OK(status[3]==g);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_SEQUENTIAL));
    span(158,178);
    OK(status[3]==g);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_NORMAL));
    span(226,256);
    OK(status[3]>g && status[8]+160<=((BEGIN+256*M)/4096));
    OK(pread(fd,buf,sizeof(buf),BEGIN+256*M)==0);
    OK(cmd(0,0)==8 && !close(ctl));
    int pid=fork(), rc;
    OK(pid>=0);
    if(!pid){
        ctl=open(DEVICE,O_RDWR);
        OK(ctl>=0 && cmd(3,fd)==8 && cmd(256,0)<0);
        kill(getpid(),SIGKILL);
        _exit(1);
    }
    OK(waitpid(pid,&rc,0)==pid && WIFSIGNALED(rc) && WTERMSIG(rc)==SIGKILL);
    ctl=open(DEVICE,O_RDWR);
    OK(ctl>=0);
    state(0,0);
    OK(!close(fd) && !close(ctl));
    puts("PASS-EDGE caps reader writer jump advice truncate EOF kill");
    puts("PASS-CONTENT");
}

int main(int argc,char **argv)
{
    OK(argc>=2 && !access("/mnt/guest.sh",R_OK));
    if(!strcmp(argv[1],"seed")){
        fd=open(PATH,O_CREAT|O_EXCL|O_WRONLY,0644);
        OK(fd>=0 && !ftruncate(fd,5120LL*M));
        for(unsigned i=BEGIN;i<BEGIN+266*M;i+=sizeof(ref)){
            fill(i); OK(pwrite(fd,ref,sizeof(ref),i)==sizeof(ref));
        }
        OK(!fsync(fd) && !close(fd));
        return 0;
    }
    OK(argc==6);
    int nfs=!strcmp(argv[1],"nfs");
    fd=open(PATH,O_RDONLY);
    ctl=open(DEVICE,O_RDWR);
    int f=nfs ? open("/tmp/nfs-read/big",O_RDONLY) : fd;
    OK(fd>=0 && ctl>=0 && f>=0 && lseek(f,0,SEEK_END)==5120LL*M);
    state(0,0);
    if (!atoi(argv[4])) { edges(); return 0; }
    int mode=atoi(argv[2]);
    if (mode) OK(cmd(mode,fd)==8);
    scan(f,mode,atoi(argv[4]),atoi(argv[5])*1024);
    OK(!status[6]);
    if (mode) OK(cmd(0,0)==8);
    state(0,0);
    if(nfs) OK(!close(f));
    OK(!close(fd) && !close(ctl));
    puts("PASS-CONTENT");
    return 0;
}
