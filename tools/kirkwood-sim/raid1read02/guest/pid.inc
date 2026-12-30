/* No external target. One consenting child in the synthetic guest. */
#include <sys/wait.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/pidfd.h>
static void putnum(int p,int n){require(write(p,&n,sizeof(n))==sizeof(n));}
static int getnum(int p){int n;require(read(p,&n,sizeof(n))==sizeof(n));return n;}
static void showwatch(void){
    int f=open("/proc/rdwatch",O_RDONLY);
    char b[1024];require(f>=0);
    int n=read(f,b,sizeof(b)-1);
    require(n>0 && !close(f));
    b[n]=0;fputs(b,stdout);
}
static int pidtest(void){
    const char *ra="/sys/block/md0/queue/read_ahead_kb";
    int to[2],ack[2];
    require(!pipe(to)&&!pipe(ack));
    fflush(stdout);
    pid_t pid=fork();
    require(pid>=0);
    if(!pid){
        close(to[1]); close(ack[0]);
        int fd=open_big(),same=dup(fd),separate=open_big();
        require(same>=0);
        putnum(ack[1],fd);
        for(int k=0;k<6;k++){
            require(getnum(to[0])==k);
            unsigned pos=k==2?64*M:k==4?128*M:k==5?192*M:k==3?16*M:k*8*M;
            if(k==4){
                void *p=mmap(NULL,8*M,PROT_READ,MAP_PRIVATE,same,pos);
                require(p!=MAP_FAILED);
                for(unsigned j=0;j<8*M;j+=STEP){
                    fill(pos+j,STEP);require(!memcmp(ref,(char*)p+j,STEP));
                }
                require(!munmap(p,8*M));
            } else {
                for(unsigned j=0;j<8*M;j+=STEP)
                    check_step(k==2?separate:k==1?same:fd,pos+j);
            }
            putnum(ack[1],k);
        }
        require(getnum(to[0])==6);
        int alt=open("/tmp/data/payload",O_RDONLY);
        require(alt>=0 && dup2(alt,fd)==fd);
        putnum(ack[1],6);
        require(getnum(to[0])==7);
        _exit(0);
    }
    close(to[0]); close(ack[1]);
    int slot=getnum(ack[0]);
    struct stat expected,remote;
    require(!stat("/tmp/data/big",&expected));
    int proc=pidfd_open(pid,0);
    require(proc>=0);
    int dummy=pidfd_getfd(proc,100000,0);
    require(dummy<0 && errno==EBADF);
    for(int k=0;k<6;k++){
        if(k==1||k==3||k==4||k==5){
            if(k==5) control(ra,"128");
            int d=pidfd_getfd(proc,slot,0);
            require(d>=0 && !fstat(d,&remote) && remote.st_dev==expected.st_dev &&
                    remote.st_ino==expected.st_ino);
            event(d,(k==1||k==4)?POSIX_FADV_SEQUENTIAL:POSIX_FADV_NORMAL);
            require(!close(d));
        }
        printf("PHASE %d\n",k);
        reset(1);
        putnum(to[1],k);
        require(getnum(ack[0])==k);
        usleep(100000);showwatch();
    }
    unsigned long long t=now(CLOCK_PROCESS_CPUTIME_ID);
    for(int i=0;i<64;i++){
        int d=pidfd_getfd(proc,slot,0);
        require(d>=0 && !fstat(d,&remote) && remote.st_dev==expected.st_dev &&
                remote.st_ino==expected.st_ino);
        event(d,(i&1)?POSIX_FADV_NORMAL:POSIX_FADV_SEQUENTIAL);
        require(!close(d));
    }
    printf("CHANGE 64 %llu\n",now(CLOCK_PROCESS_CPUTIME_ID)-t);
    putnum(to[1],6);require(getnum(ack[0])==6);
    int moved=pidfd_getfd(proc,slot,0);
    require(moved>=0 && !fstat(moved,&remote) && remote.st_ino!=expected.st_ino);
    require(!close(moved) && !close(proc));putnum(to[1],7);
    int status;
    require(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0);
    puts("PID PASS EBADF REUSE");
    return 0;
}

static int contraction(const char *mode) {
    int fd=open_big();
    reset(8192);
    for(unsigned j=0;j<40*M;j+=STEP) check_step(fd,j);
    usleep(100000);showwatch();snapshot(fd,40*M);
    reset(!strcmp(mode,"cut")?128:1);
    for(unsigned j=40*M;j<72*M;j+=STEP) check_step(fd,j);
    usleep(100000);showwatch();snapshot(fd,72*M);
    require(!close(fd));
    return 0;
}
