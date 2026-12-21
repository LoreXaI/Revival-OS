// SPDX-License-Identifier: GPL-3.0-or-later
/* Guest initramfs only. No data device, network setup or control of a real NIC. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#define ROOT "/sys/module/mv643xx_eth/parameters/"
#define SZ ROOT "f25_sizes"
#define T ROOT "t0_capture"
#define F ROOT "f25_capture"
#define PROC "/proc/mv_f25/"
#define FLOW "1,601,1,2,1234,5678,602,2,1,1234,5678"
static unsigned checks, refused;
#define CHECK(b) do { ++checks; if (!(b)) {printf("F25_FAIL line=%d errno=%d\n", __LINE__, errno); exit(1);} } while(0)
static void mode(const char *p, unsigned mask) {
    struct stat s;
    CHECK(!lstat(p,&s) && S_ISREG(s.st_mode) && s.st_uid==0 && (s.st_mode&07777)==mask);
}
static void put(const char *p,const char *s,int code) {
    int fd=open(p,O_WRONLY);
    CHECK(fd>=0);
    ssize_t n=write(fd,s,strlen(s));
    if(code){
        if(n!=-1 || errno!=code) printf("F25_UNEXPECTED path=%s n=%zd expected=%d\n",p,n,code);
        CHECK(n==-1 && errno==code);
        ++refused;
    } else CHECK(n==(ssize_t)strlen(s));
    CHECK(!close(fd));
}
static void get(const char *p,const char *s) {
    char buf[4096];
    int fd=open(p,O_RDONLY);
    CHECK(fd>=0);
    ssize_t n=read(fd,buf,sizeof buf);
    CHECK(n>0 && n<(ssize_t)sizeof buf);
    buf[n]=0;
    CHECK(strcmp(p,T)==0 ? strncmp(buf,s,strlen(s))==0 : strcmp(buf,s)==0);
    CHECK(!close(fd));
}
static void busy(const char *p) {
    CHECK(open(p,O_RDONLY)==-1 && errno==EBUSY);
    ++refused;
}
static void sample(const char *phase, unsigned cap) {
    FILE *f=fopen("/proc/meminfo","r");
    char line[256];
    int free_k=-1,vm_k=-1,av_k=-1,slab_k=-1;
    CHECK(f);
    while(fgets(line,sizeof line,f)){
        if(sscanf(line,"MemFree: %d",&free_k)==1) continue;
        if(sscanf(line,"MemAvailable: %d",&av_k)==1) continue;
        if(sscanf(line,"VmallocUsed: %d",&vm_k)==1) continue;
        if(sscanf(line,"Slab: %d",&slab_k)==1) continue;
    }
    CHECK(feof(f) && !ferror(f));
    CHECK(!fclose(f));
    CHECK(free_k>=0 && vm_k>=0 && av_k>=0 && slab_k>=0);
    int pcp=0, high=0, zones=0, val, pgfree=-1, pgalloc=0;
    f=fopen("/proc/zoneinfo","r");
    CHECK(f);
    while(fgets(line,sizeof line,f)){
        if(sscanf(line," count: %d",&val)==1){pcp+=val; zones++;}
        if(sscanf(line," high: %d",&val)==1) high+=val;
    }
    CHECK(feof(f) && !ferror(f));
    CHECK(!fclose(f));
    f=fopen("/proc/vmstat","r");
    CHECK(f);
    while(fgets(line,sizeof line,f)){
        if(sscanf(line,"pgfree %d",&pgfree)==1) continue;
        if(sscanf(line,"pgalloc_%*s %d",&val)==1) pgalloc+=val;
    }
    CHECK(feof(f) && !ferror(f));
    CHECK(!fclose(f));
    CHECK(pgfree>=0 && pgalloc>0 && zones>0 && high>0 && sysconf(_SC_PAGESIZE)==4096);
    printf("F25_MEM %u %s %d %d %d %d %d %d %d %d\n",cap,phase,free_k,av_k,vm_k,slab_k,pcp,high,pgalloc,pgfree);
}
static unsigned long long now(void){
    struct timespec t;
    CHECK(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (unsigned long long)t.tv_sec*1000000000+t.tv_nsec;
}
static void trial(unsigned id,unsigned p0,unsigned p1,unsigned e0,unsigned e1,int automatic){
    char request[96], expect[96], flow[96], buf[156];
    const char *files[]={PROC"events0",PROC"events1",PROC"poll0",PROC"poll1"};
    int fds[4]={-1,-1,-1,-1};
    int wrap=automatic;
    int mode=automatic?1:2;
    CHECK(!!p1==!!e1);
    put(ROOT"t0_peer",p1?"602":"0",0);
    snprintf(request,sizeof request,"%u,%u,%u,%u,%d",p0,p1,e0,e1,wrap);
    snprintf(expect,sizeof expect,"%u %u %u %u %d\n",p0,p1,e0,e1,wrap);
    snprintf(flow,sizeof flow,"%d,601,1,2,1234,5678%s",mode,e1?",602,2,1,1234,5678":"");
    printf("F25_SHAPE %u %u %u %u %u %d %d\n",id,p0,p1,e0,e1,mode,wrap);
    sample("off",id);
    unsigned long long begin=now();
    put(SZ,request,0);
    unsigned long long alloc=now()-begin;
    get(SZ,expect);
    sample("prepared",id);
    put(SZ,request,EBUSY);
    put(F,"2,601,1,2,1234,5678,601,2,1,1234,5678",EINVAL);
    put(F,"2,601,1,2,1234,5678,602,1,2,1234,5678",EINVAL);
    put(F,"1,601,1,2,1234,65536,602,2,1,1234,5678",EINVAL);
    put(F,"3,601,1,2,1234,5678,602,2,1,1234,5678",EINVAL);
    put(F,"0,601,1,2,1234,5678,602,2,1,1234,5678",EINVAL);
    put(F,e1?"2,601,1,2,1234,5678":FLOW,EINVAL);
    put(T,"1",0);
    put(F,flow,0);
    put(SZ,"0",EBUSY);
    put(F,flow,EBUSY);
    for(unsigned i=0;i<4;i++) busy(files[i]);
    sample("armed",id);
    put(F,"0",0);
    busy(files[0]);
    put(T,"0",0);
    int n=snprintf(buf,sizeof buf,"f25-v2 0 %u 0 0 0 0 0 %d 0 0 %d\n",e0,wrap,automatic);
    if(e1) snprintf(buf+n,sizeof buf-(unsigned)n,"f25-v2 1 %u 0 0 0 0 0 %d 0 0 %d\n",e1,wrap,automatic);
    get(F,buf);
    get(T,"t0-h3-v4 0 601 1 0 0 0 0 0 0\n");
    if (p1) {
        put(ROOT"t0_port","1",0);
        get(T,"t0-h3-v4 1 602 1 0 0 0 0 0 0\n");
    }
    put(T,"1",EBUSY);
    put(F,flow,EBUSY);
    for(unsigned i=0;i<4;i++) {
        if(!p1 && i%2){busy(files[i]);continue;}
        fds[i]=open(files[i],O_RDONLY);
        CHECK(fds[i]>=0 && read(fds[i],buf,sizeof buf)==0);
        put(SZ,"0",EBUSY);
    }
    for(unsigned i=0;i<4;i++) {
        if(fds[i]<0) continue;
        put(SZ,"0",EBUSY);
        CHECK(!close(fds[i]));
    }
    sample("frozen",id);
    begin=now();
    put(SZ,"0",0);
    unsigned long long release=now()-begin;
    get(SZ,"0 0 0 0 0\n");
    for(unsigned i=0;i<4;i++) busy(files[i]);
    sample("released",id);
    sleep(2);
    sample("settled",id);
    printf("F25_WALL_NS %u %llu %llu\n",id,alloc,release);
}
int main(void){
    CHECK(access("/f25-synthetic-only",F_OK)==0 && getppid()==1 && getuid()==0);
    setbuf(stdout,NULL);
    const char *p[]={SZ,F,T,ROOT"t0_peer",ROOT"t0_ifindex",ROOT"t0_offset",ROOT"t0_port"};
    for(unsigned i=0;i<7;i++) mode(p[i],0600);
    mode(PROC"poll0",0400);
    mode(PROC"poll1",0400);
    mode(PROC"events0",0400);
    mode(PROC"events1",0400);
    get(SZ,"0 0 0 0 0\n");
    put(T,"1",EINVAL);
    put(F,FLOW,EINVAL);
    put(SZ,"0,0,0,0,0",EINVAL);
    put(SZ,"4096,4096,1,1,0",EINVAL);
    put(SZ,"0,0,0,4096,0",EINVAL);
    put(SZ,"4096,4096,4096,4096,2",EINVAL);
    put(SZ,"4096,4096,4096,4096,0,1",EINVAL);
    put(ROOT"t0_ifindex","601",0);
    put(SZ,"131072,0,262144,0,0",EINVAL);
    put(SZ,"32768,262144,262144,262144,0",EINVAL);
    put(SZ,"32768,0,1048576,0,0",EINVAL);
    put(SZ,"32768,0,262143,0,0",EINVAL);
    put(SZ,"32768,32768,524288,524288,0",EINVAL);
    put(SZ,"32768,32768,524288,4096,0",EINVAL);
    put(SZ,"32768,32768,4096,524288,1",EINVAL);
    get(SZ,"0 0 0 0 0\n");
    sleep(2);
    trial(1,32768,32768,32768,32768,0);
    trial(2,32768,32768,65536,65536,0);
    trial(3,32768,32768,131072,131072,0);
    trial(4,32768,32768,262144,262144,0);
    trial(5,32768,0,262144,0,0);
    trial(6,32768,0,524288,0,0);
    trial(7,65536,65536,262144,262144,0);
    trial(8,65536,32768,262144,131072,0);
    trial(9,32768,32768,262144,262144,1);
    put(ROOT"t0_ifindex","0",0);
    put(ROOT"t0_peer","0",0);
    put(ROOT"t0_port","0",0);
    sample("idle",0);
    printf("F25_OK %u %u\n",checks,refused);
    return 0;
}
