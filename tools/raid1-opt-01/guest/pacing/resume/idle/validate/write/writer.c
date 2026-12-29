// SPDX-License-Identifier: GPL-3.0-or-later
#define main old_main
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wreturn-type"
#include "measure.c"
#pragma GCC diagnostic pop
#undef main
#include <sys/wait.h>
#include <sys/syscall.h>

struct attr {
    uint32_t size,policy;
    uint64_t flags;
    int32_t nice;
    uint32_t priority;
    uint64_t runtime,deadline,period;
    uint32_t min,max;
};

static void shorter(void){
    struct attr a={0};
    OK(!syscall(380+1,0,&a,sizeof(a),0));
    OK(!a.policy && !a.nice);
    printf("SLICE %llu ",(number)a.runtime);
    a.runtime=250000;
    OK(!syscall(380,0,&a,0));
    OK(!syscall(381,0,&a,sizeof(a),0) && a.runtime==250000);
    printf("%llu\n",(number)a.runtime);
}

struct delivery { number t[64],end; unsigned overlap; };
static int kind;
static struct delivery run(int write_mode,int pause_mode,int reverse){
    struct delivery d={0};
    int fd=open(write_mode?"/tmp/data/sink":"/tmp/data/payload",((write_mode && (kind==5 || kind==7)) ? 0 : O_DIRECT)|(write_mode?O_WRONLY:O_RDONLY));
    OK(fd>=0);
    number t=now();
    for(unsigned i=0;i<64;i++){
        unsigned n=reverse?63-i:i;
        if(write_mode){
            for(unsigned j=0;j<sizeof(buf);j++)buf[j]=(unsigned char)(j*31+(j>>8)+n);
            OK(pwrite(fd,buf,sizeof(buf),n*sizeof(buf))==(ssize_t)sizeof(buf));
            if((i+1)%(kind>=6?64:8)==0)OK(!fsync(fd));
        }else{
            OK(pread(fd,buf,sizeof(buf),n*sizeof(buf))==(ssize_t)sizeof(buf));
            for(unsigned j=0;j<sizeof(buf);j++)OK(buf[j]==(unsigned char)(j*31+(j>>8)+n));
        }
        d.end=now();
        d.t[i]=d.end-t;
        t=d.end;
        if(!idle())d.overlap++;
        if(pause_mode && (i+1)%8==0 && i<63)usleep(2000);
    }
    OK(!close(fd));
    return d;
}

static void dump(struct delivery *d,number start,int id){
    OK(d->overlap && d->end>start);
    printf("JOB %d %u %llu",id,d->overlap,d->end-start);
    for(int i=0;i<64;i++)printf(" %llu",d->t[i]);
    puts("");
}
int main(int argc,char **argv){
    OK(argc==2 && idle());
    kind=atoi(argv[1]);
    OK(kind>=1 && kind<=7);
    int h=open(DIR "sync_action",O_WRONLY);
    OK(h>=0);
    int go[2],reply[2],status;
    struct delivery b={0};
    pid_t pid=-1;
    fflush(stdout);
    if(kind>=2){
        OK(!pipe(go) && !pipe(reply));
        pid=fork();
        OK(pid>=0);
        if(!pid){
            char a;
            close(go[1]); close(h);
            OK(read(go[0],&a,1)==1);
            b=run(kind!=2,0,1);
            OK(write(reply[1],&b,sizeof(b))==sizeof(b));
            _exit(0);
        }
        close(reply[1]);
    }
    if(kind==4)shorter();
    snap();
    number start=now();
    OK(write(h,"check",5)==5 && !close(h) && !idle());
    if(pid>0)OK(write(go[1],"1",1)==1);
    struct delivery a=run(0,kind==1,0);
    if(pid>0){
        OK(read(reply[0],&b,sizeof(b))==sizeof(b));
        OK(waitpid(pid,&status,0)==pid && WIFEXITED(status) && !WEXITSTATUS(status));
    }
    unsigned n=0;
    while(!idle()){OK(n++<1000); usleep(10000);}
    number end=now();
    snap();
    OK(!strcmp(get(DIR "last_sync_action"),"check\n") && !strcmp(get(DIR "mismatch_cnt"),"0\n"));
    printf("MIX %d %llu\n",kind,end-start);
    dump(&a,start,0);
    if(pid>0)dump(&b,start,1);
    return 0;
}
