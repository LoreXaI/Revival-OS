/* Compare costs in an ARM926 guest only. No own storage or ATA endpoint. */
#define main mock_entry
#include "mock.c"
#undef main
#include <sys/resource.h>
static long long us(struct timeval t) { return 1000000LL*t.tv_sec+t.tv_usec; }
static long long cpu(int who)
{
    struct rusage r;
    assert(!getrusage(who,&r));
    return us(r.ru_utime)+us(r.ru_stime);
}
static long long wall(void)
{
    struct timespec t;
    assert(!clock_gettime(CLOCK_MONOTONIC,&t));
    return 1000000LL*t.tv_sec+t.tv_nsec/1000;
}
static void run(int round,int native,int active)
{
    long long t=wall(),self=cpu(RUSAGE_SELF),kids=cpu(RUSAGE_CHILDREN);
    if (native) verify(active?SPIN:NORMAL,active?"spinning":"standby",1,1);
    else {
        int f[2]; assert(!pipe(f));
        pid_t p=fork();
        assert(p>=0);
        if (!p) {
            close(f[0]); assert(dup2(f[1],1)==1); close(f[1]);
            assert(!setenv("LD_PRELOAD","/mnt/reply.so",1));
            assert(!setenv("REPLY",active?"255":"0",1));
            execlp("timeout","timeout","-k","1","4","smartctl","-d","sat,16",
                "-n","standby,90,91","/tmp/mock/disk",(char *)NULL);
            _exit(1);
        }
        close(f[1]);
        char data[2048]={0};
        size_t used=0; ssize_t n;
        while ((n=read(f[0],data+used,sizeof(data)-used-1))>0) used+=n;
        close(f[0]);
        int st;
        assert(!n && waitpid(p,&st,0)==p && WIFEXITED(st) && WEXITSTATUS(st)==(active?0:90));
        assert(strstr(data,active?"Device is in ACTIVE or IDLE mode\n":"Device is in STANDBY mode, exit(90)\n"));
    }
    long long delta=wall()-t;
    printf("PROBE %d %d %d %lld %lld %lld\n",round,native,active,delta,cpu(RUSAGE_SELF)-self,cpu(RUSAGE_CHILDREN)-kids);
}
int main(void)
{
    char line[1024]; FILE *cmd=fopen("/proc/cmdline","r");
    assert(cmd && fgets(line,sizeof(line),cmd) && strstr(line,"opt01.synthetic=1"));
    fclose(cmd);
    struct stat s;
    assert(!lstat("/tmp/mock/disk",&s) && S_ISREG(s.st_mode));
    obs=mmap(NULL,sizeof(*obs),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    assert(obs!=MAP_FAILED);
    for (int i=0;i<8;i++) {
        run(i,(i/2)%2,i%2);
        run(i,1-(i/2)%2,i%2);
    }
    return 0;
}
