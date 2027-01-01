#define _GNU_SOURCE
#include <arpa/inet.h>
#include <fcntl.h>
#include <linux/tcp.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <errno.h>
#define OK(e) do { if(!(e)){perror(#e);exit(1);} } while(0)
#define STEP 65536
#define MAX 256
static unsigned char expected[MAX][STEP], data[MAX][STEP];
static unsigned long long us(void)
{
    struct timespec t;
    OK(!clock_gettime(CLOCK_MONOTONIC,&t));
    return t.tv_sec*1000000ULL+t.tv_nsec/1000;
}
static void pattern(unsigned seed,int n)
{
    unsigned v=12431+seed;
    for(int i=0;i<n;i++)
        for(int j=0;j<STEP;j++){
            v=v*1664525u+1013904223u;
            expected[i][j]=v>>24;
        }
    memset(data,0,n*STEP);
}
static void credit(unsigned mode)
{
    int f=open("/proc/lab_credit",O_WRONLY);
    if(f<0){OK(!mode && errno==ENOENT);return;}
    OK(dprintf(f,"%u %u\n",mode,mode?65536:0)>0); OK(!close(f));
}
static void report(const char *id,int phase,unsigned *times,int n,unsigned drain)
{
    printf("DOSE %s %d %u",id,phase,drain);
    for(int i=0;i<n;i++) printf(" %u",times[i]);
    puts("");
}
static void nfs(const char *id, int seed)
{
    int n=64;
    pattern(seed,n);
    int f=open("/tmp/nfs-read/blob",O_WRONLY|O_CREAT|O_TRUNC,0666);OK(f>=0);
    unsigned times[MAX];
    unsigned long long last=us(),now;
    for(int i=0;i<n;i++){
        OK(write(f,expected[i],STEP)==STEP);
        now=us(); times[i]=now-last;last=now;
    }
    OK(!fsync(f));OK(!close(f));
    unsigned drain=us()-last;
    f=open("/tmp/data/blob",O_RDONLY); OK(f>=0);
    for(int i=0;i<n;i++) OK(read(f,data[i],STEP)==STEP);
    OK(read(f,data[0],1)==0);
    OK(!close(f)); OK(!memcmp(expected,data,n*STEP));
    report(id,seed,times,n,drain);
}
static struct sockaddr_in addr(int port)
{
    struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons(port),.sin_addr.s_addr=inet_addr("198.18.0.1")};
    return a;
}
static void peer(int pid)
{
    char path[80]; snprintf(path,sizeof path,"/proc/%d/ns/net",pid);
    int f=open(path,O_RDONLY); OK(f>=0 && !setns(f,CLONE_NEWNET)); close(f);
}
static int listener(int port,char how)
{
    struct sockaddr_in a=addr(port);
    int f=socket(AF_INET,SOCK_STREAM,0),one=1,k=65536;
    OK(f>=0); OK(!setsockopt(f,SOL_SOCKET,SO_REUSEADDR,&one,sizeof one));
    if(how=='S') OK(!setsockopt(f,IPPROTO_TCP,TCP_WINDOW_CLAMP,&k,sizeof k));
    if(how=='B') OK(!setsockopt(f,SOL_SOCKET,SO_RCVBUF,&k,sizeof k));
    OK(!bind(f,(void*)&a,sizeof a)); OK(!listen(f,2));
    return f;
}
static int connect_peer(int port)
{
    struct sockaddr_in a=addr(port);
    int f=socket(AF_INET,SOCK_STREAM,0);
    OK(f>=0); OK(!connect(f,(void*)&a,sizeof a));
    return f;
}
static void done(int id)
{
    int st;
    OK(waitpid(id,&st,0)==id && WIFEXITED(st) && !WEXITSTATUS(st));
}
static void sent(int f,const char *id,int phase)
{
    struct tcp_info v={0}; socklen_t len=sizeof v;
    OK(!getsockopt(f,IPPROTO_TCP,TCP_INFO,&v,&len));
    printf("SEND %s %d %u %u %u %u %llu %llu %llu %llu %u %u %u\n",id,phase,
           v.tcpi_snd_mss,v.tcpi_snd_cwnd,v.tcpi_rtt,v.tcpi_total_retrans,
           v.tcpi_bytes_retrans,v.tcpi_rwnd_limited,v.tcpi_busy_time,v.tcpi_sndbuf_limited,
           v.tcpi_unacked,v.tcpi_notsent_bytes,v.tcpi_snd_wscale);
}
static void rec(int f,const char *id,int phase)
{
    int buf=0,clamp=0; socklen_t size=sizeof buf;
    OK(!getsockopt(f,SOL_SOCKET,SO_RCVBUF,&buf,&size));
    OK(!getsockopt(f,IPPROTO_TCP,TCP_WINDOW_CLAMP,&clamp,&size));
    printf("RCV %s %d %d %d\n",id,phase,buf,clamp);
}
static void sample(const char *where)
{
    char line[384];
    FILE *f=fopen("/proc/lab_credit","r");OK(f);
    OK(fgets(line,sizeof line,f));
    printf("PAUSE %s %llu %s",where,us(),line);
    fclose(f);
}
static void tcp(const char *id,int pid,int n,int full,int pause_ms,int duo)
{
    int l=listener(4224,*id);
    pattern(89,n);
    int mode=(*id=='C')?atoi(id+1):0;
    int ctl[2]; OK(!pipe(ctl));
    int bulk=fork(); OK(bulk>=0);
    if(!bulk){
        close(ctl[1]); close(l); peer(pid);
        int f=connect_peer(4224);
        char c;
        for(int p=0;p<3;p++){
            int blocks=p==0?16:p==1?n:32;
            OK(read(ctl[0],&c,1)==1);
            for(int i=0;i<blocks;i++) OK(send(f,expected[i],STEP,0)==STEP);
            OK(read(f,&c,1)==1 && c=='K');
            sent(f,id,p);
        }
        close(f);exit(0);
    }
    close(ctl[0]);
    int f=accept(l,NULL,NULL); OK(f>=0);close(l);
    rec(f,id,-1);
    for(int p=0;p<3;p++){
        int blocks=p==0?16:p==1?n:32;
        int aux=0,echo=0;
        unsigned times[MAX];
        if(p==1 && duo){
            int s=listener(4225,0);
            aux=fork();OK(aux>=0);
            if(!aux){
                close(s);close(f);peer(pid);
                int a=connect_peer(4225);
                unsigned spans[160]; char c;
                unsigned long long start=us();
                for(int j=0;j<160;j++){
                    OK(write(a,"x",1)==1); OK(read(a,&c,1)==1 && c=='x');
                    unsigned long long now=us();spans[j]=now-start;start=now;
                }
                report(id,3,spans,160,0); close(a);exit(0);
            }
            echo=fork();OK(echo>=0);
            if(!echo){
                close(f);int a=accept(s,NULL,NULL); OK(a>=0);char c;
                for(int j=0;j<160;j++){OK(read(a,&c,1)==1 && c=='x');OK(write(a,"x",1)==1);}
                close(a);exit(0);
            }
            close(s);
        }
        memset(data,0,blocks*STEP);
        credit(p==1?mode:0);
        unsigned long long last=us(),now;
        if(p==1 && pause_ms<0) sample("pre");
        OK(write(ctl[1],"g",1)==1);
        if(p==1 && pause_ms<0){
            usleep(-pause_ms*1000);
            sample("post");
        }
        for(int i=0;i<blocks;i++){
            if(p==1 && pause_ms>0 && i==16) usleep(pause_ms*1000);
            OK(recv(f,data[i],STEP,MSG_WAITALL)==STEP);
            if(full) OK(!memcmp(expected[i],data[i],STEP));
            now=us(); times[i]=now-last;last=now;
        }
        OK(write(f,"K",1)==1);
        if(aux){done(aux);done(echo);}
        unsigned drain=us()-last;
        OK(!memcmp(expected,data,blocks*STEP));
        report(id,p,times,blocks,drain);
        rec(f,id,p);
        if(*id=='S' && p==1){
            int zero=0;
            OK(setsockopt(f,IPPROTO_TCP,TCP_WINDOW_CLAMP,&zero,sizeof zero)<0 && errno==EINVAL);
            puts("CLAMP-ZERO-EINVAL");
        }
    }
    close(f);close(ctl[1]);done(bulk);
}
#include "pacing.inc"
int main(int argc,char **argv)
{
    if(argc==6 && !strcmp(argv[1],"tx")){tx(argv[2],atoi(argv[3]),atoi(argv[4]),atoi(argv[5]));return 0;}
    if(argc==4 && !strcmp(argv[1],"nfs")){nfs(argv[2],atoi(argv[3]));return 0;}
    if(argc==7){tcp(argv[1],atoi(argv[2]),atoi(argv[3]),atoi(argv[4]),atoi(argv[5]),atoi(argv[6]));return 0;}
    return 2;
}
