/* Only inside the isolated ARM926 guest. Exercise the actual policy code. */
#define main sampler_entry
#include "health.c"
#undef main
#include <sys/resource.h>
#include <time.h>
static long long us(struct timeval t) { return 1000000LL*t.tv_sec+t.tv_usec; }
static long long cpu(int who)
{
    struct rusage r;
    REQ(!getrusage(who,&r));
    return us(r.ru_utime)+us(r.ru_stime);
}
static long long elapsed(void)
{
    struct timespec t;
    REQ(!clock_gettime(CLOCK_MONOTONIC,&t));
    return 1000000LL*t.tv_sec+t.tv_nsec/1000;
}
static long births(void)
{
    char linebuf[256];
    FILE *f=fopen("/proc/stat","r");
    long n=-1;
    REQ(f);
    while (fgets(linebuf,sizeof(linebuf),f) && sscanf(linebuf,"processes %ld",&n)!=1) {}
    fclose(f); REQ(n>=0); return n;
}
int main(int argc,char **argv)
{
    char b[512],out[128];
    REQ(argc==3 && LINE("/proc/cmdline",b) && strstr(b,"opt01.synthetic=1"));
    bool fast=false;
    (void)mounted();
    long count=births();
    long long t=elapsed(),a=cpu(RUSAGE_SELF),c=cpu(RUSAGE_CHILDREN);
    if (SAME(argv[2],"ref"))
        REQ(!run(LIST("/bin/sh",LIB "health-policy.sh"),out,sizeof(out),false));
    else {
        fast=load_policy();
        FORMAT(out,"%lld %s\n",period,timer);
    }
    long long w=elapsed()-t,sa=cpu(RUSAGE_SELF)-a,ch=cpu(RUSAGE_CHILDREN)-c;
    struct rusage r;
    REQ(!getrusage(RUSAGE_SELF,&r));
    fprintf(stderr,"OPT04 %s %s %d %ld %lld %lld %lld %ld\n",argv[1],argv[2],fast,births()-count,w,sa,ch,r.ru_maxrss);
    fputs(out,stdout);
}
