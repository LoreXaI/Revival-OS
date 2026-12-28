/* SPDX-License-Identifier: GPL-2.0 */
/* Guest only. Charge full open/read to EOF/close, plus an empty device control. */
#include <stdio.h>
#include <stdint.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <time.h>
#include <sys/resource.h>
#define CHECK(v) do { if (!(v)) {fprintf(stderr,"error line=%d errno=%d\n",__LINE__,errno);exit(1);} } while(0)
static const char *names[] = {"null","interrupts","softirqs","stat","status","schedstat"};
static const char *paths[] = {"/dev/null","/proc/interrupts","/proc/softirqs","/proc/stat",
                              "/proc/self/status","/proc/self/schedstat"};
static char buf[16384];
static long long now(void)
{
    struct timespec t;
    CHECK(!clock_gettime(CLOCK_MONOTONIC, &t));
    return t.tv_sec*1000000000LL + t.tv_nsec;
}
static long long cpu(void)
{
    struct rusage u;
    CHECK(!getrusage(RUSAGE_SELF,&u));
    return (u.ru_utime.tv_sec+u.ru_stime.tv_sec)*1000000LL +
        u.ru_utime.tv_usec + u.ru_stime.tv_usec;
}
static unsigned sample(int id)
{
    int fd=open(paths[id],O_RDONLY|O_CLOEXEC);
    int total=0;
    CHECK(fd>=0);
    for (;;) {
        ssize_t n=read(fd,buf+total,sizeof(buf)-total-1);
        CHECK(n>=0);
        if (!n) break;
        total+=n;
        CHECK(total<sizeof(buf)-1);
    }
    CHECK(close(fd)==0 && (id==0 || total>0));
    buf[total]=0;
    return total;
}
int main(int argc,char **argv)
{
    CHECK(argc==2);
    alarm(22);
    if (!strcmp(argv[1],"burn")) {
        long long start=now();
        volatile unsigned x=3;
        do {
            for(unsigned i=0;i<8192;i++) x=x*31+1;
        } while (now()-start<3000000000LL);
        return 0;
    }
    const int count=!strcmp(argv[1],"plus")?6:5;
    char path[80];
    snprintf(path,sizeof(path),"/proc/%ld/schedstat",(long)getpid());
    int fd=open(path,O_RDONLY);
    if (count==5) {
        CHECK(fd<0 && errno==ENOENT);
        puts("schedstat absent ENOENT");
    } else {
        unsigned long long runtime,delay;
        unsigned long pcount;
        CHECK(fd>=0 && close(fd)==0);
        usleep(30000);
        sample(5);
        CHECK(sscanf(buf,"%llu %llu %lu",&runtime,&delay,&pcount)==3 && runtime && pcount);
        printf("schedstat present %llu %llu %lu\n",runtime,delay,pcount);
    }
    for (int id=1;id<count;id++) {
        sample(id);
        if (id==1) CHECK(strstr(buf,"CPU0"));
        if (id==2) CHECK(strstr(buf,"NET_RX") && strstr(buf,"TIMER"));
        if (id==3) CHECK(strstr(buf,"\nintr ") && strstr(buf,"\nsoftirq "));
        if (id==4) CHECK(strstr(buf,"voluntary_ctxt_switches:") && strstr(buf,"nonvoluntary_ctxt_switches:"));
    }
    for (int block=-1;block<8;block++) {
        for (int j=0;j<count;j++) {
            int id=((block&1?count-1-j:j)+(block+1)/2)%count;
            int samples=block<0?8:128;
            long long t=now(),u=cpu();
            unsigned bytes=0;
            for (int n=0;n<samples;n++) bytes+=sample(id);
            u=cpu()-u;
            t=now()-t;
            if (block>=0) printf("batch %d %s %d %u %lld %lld\n",block,names[id],samples,bytes,t,u);
        }
    }
    return 0;
}
