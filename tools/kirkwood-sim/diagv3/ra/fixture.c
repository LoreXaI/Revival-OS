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
static int ctl,fd;
static unsigned status[8], buf[16384], ref[16384];
static void fill(unsigned off){
    for(unsigned i=0;i<16384;i++) ref[i]=((off/4+i)*2654435761u)^0x5aa5c39eu;
}
static ssize_t cmd(unsigned mode,int target){
    unsigned msg[2]={mode,target};
    return write(ctl,msg,8);
}
static void state(unsigned mode){
    OK(read(ctl,status,32)==32 && status[0]==3 && status[1]==mode && !status[6]);
    printf("RA mode=%u hits=%u grant=%u first=%u breaks=%u conflicts=%u other=%u\n",
        status[1],status[2],status[3],status[4],status[5],status[6],status[7]);
}
static void scan(int file,unsigned off,unsigned length){
    for(unsigned p=off;p<off+length;p+=sizeof(buf)){
        fill(p);
        OK(pread(file,buf,sizeof(buf),p)==sizeof(buf) && !memcmp(buf,ref,sizeof(buf)));
    }
}
static unsigned resident(int f,unsigned end){
    unsigned char vec[512];
    void *p=mmap(NULL,2*M,PROT_READ,MAP_SHARED,f,end);
    usleep(100000);
    OK(p!=MAP_FAILED && !mincore(p,2*M,vec) && !munmap(p,2*M));
    unsigned n=0;
    for(unsigned j=0;j<512;j++) n+=vec[j]&1;
    printf("RESIDENT after_MiB=%u pages=%u\n",end/M,n);
    return n;
}
int main(int argc,char **argv){
    OK(argc==2 && !access("/mnt/test",R_OK));
    setbuf(stdout,NULL);
    if(!strcmp(argv[1],"seed")){
        fd=open(PATH,O_CREAT|O_EXCL|O_WRONLY,0644);
        OK(fd>=0);
        for(unsigned i=0;i<40*M;i+=sizeof(ref)){
            fill(i); OK(write(fd,ref,sizeof(ref))==sizeof(ref));
        }
        OK(!fsync(fd) && !close(fd));
        return 0;
    }
    fd=open(PATH,O_RDONLY);
    ctl=open(DEVICE,O_RDWR);
    OK(ctl>=0 && fd>=0); state(0);
    if(!strcmp(argv[1],"guard")){
        OK(open("/proc/revival_hr",O_RDWR)==-1 && errno==EBUSY);
        OK(open(DEVICE,O_RDWR)==-1 && errno==EBUSY);
        OK(cmd(3,fd)==-1 && cmd(128,fd)==-1 && cmd(1,-1)==-1);
        OK(!close(ctl));
        int child=fork();
        OK(child>=0);
        if(!child){
            ctl=open(DEVICE,O_RDWR); OK(ctl>=0 && cmd(1,fd)==8);
            kill(getpid(),SIGKILL);
            _exit(1);
        }
        int st; OK(waitpid(child,&st,0)==child && WIFSIGNALED(st));
        ctl=open(DEVICE,O_RDWR); OK(ctl>=0); state(0);
    }else if(!strcmp(argv[1],"grow")){
        OK(cmd(1,fd)==8);
        scan(fd,0,16*M); state(1); OK(!status[3]); resident(fd,16*M);
        scan(fd,16*M,8*M); state(1); OK(status[3] && status[4]>=4096);
        resident(fd,24*M); OK(cmd(0,0)==8); state(0);
        scan(fd,24*M,4*M); OK(resident(fd,28*M)<=64);
    }else if(!strcmp(argv[1],"gap")){
        OK(cmd(1,fd)==8);
        scan(fd,0,10*M); scan(fd,12*M,10*M);
        int other=open(PATH,O_RDONLY); OK(other>=0);
        scan(other,22*M,4*M); state(1); OK(!status[3] && status[7]); close(other);
    }else{
        OK(cmd(128,fd)==8 && cmd(1,fd)==-1);
        int f=open(PATH,O_RDONLY); OK(f>=0);
        scan(fd,0,4*M); state(128); OK(resident(fd,4*M)<=64);
        OK(cmd(0,0)==8); scan(fd,4*M,4*M); OK(resident(fd,8*M)>=128);
        OK(cmd(256,fd)==8); scan(fd,8*M,4*M); state(256); OK(resident(fd,12*M)<=128);
        OK(cmd(2,fd)==8); scan(fd,12*M,M); state(2); OK(!resident(fd,13*M));
        OK(cmd(0,0)==8); scan(f,16*M,4*M); OK(resident(f,20*M)>=128);
        close(f);
    }
    OK(!close(ctl) && !close(fd));
    printf("OK %s\n",argv[1]); return 0;
}
