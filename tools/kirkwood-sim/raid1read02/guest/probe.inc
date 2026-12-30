/* Compiled only in the isolated guest. Compare every word by file position. */
#include <time.h>
#include <sys/mman.h>
#define STEP (64u<<10)
static unsigned char vec[END/4096];
static unsigned long long dt[264];
static unsigned long long now(clockid_t id) {
    struct timespec t;
    require(!clock_gettime(id,&t));
    return t.tv_sec*1000000000ULL+t.tv_nsec;
}
static void check_step(int fd,unsigned at) {
    fill(at,STEP);
    require(pread(fd,buf,STEP,at)==STEP && !memcmp(buf,ref,STEP));
}
static void event(int fd,int advice){
    require(!posix_fadvise(fd,0,0,advice));
}
static void reset(int cap){
    char num[16];
    snprintf(num,sizeof(num),"%d",cap);
    control("/proc/rdwatch",num);
}
static void snapshot(int fd,unsigned offset) {
    unsigned n=0,future=0;
    void *p=mmap(NULL,END,PROT_READ,MAP_PRIVATE,fd,0);
    require(p!=MAP_FAILED && !mincore(p,END,vec));
    for(unsigned i=0;i<sizeof(vec);i++) if(vec[i]&1){
        n++;
        if(i*4096>=offset) future++;
    }
    require(!munmap(p,END));
    printf("RESIDENT %u %u %u\n",offset,n,future);
}
static int open_big(void) {
    int fd=open("/tmp/data/big",O_RDONLY);
    require(fd>=0);
    return fd;
}
int main(int argc,char **argv){
    require(argc==4 && !access("/mnt/guest.sh",R_OK));
    if(!strcmp(argv[1],"seed")) return seedmain(argc,argv);
    const char *mode=argv[1];
    unsigned count=atoi(argv[2])*1024u, cap=atoi(argv[3]);
    unsigned start=0, events=0;
    require(count && count<=END && !(count%STEP));
    int fd=open_big();
    if(!strcmp(mode,"seek")) start=128*M;
    if(!strcmp(mode,"prime") || !strcmp(mode,"clean")){
        int other=open_big();
        for(unsigned i=0;i<16*M;i+=STEP) check_step(other,i);
        require(!close(other));
        start=16*M;
    }
    if(!strcmp(mode,"keep") || !strcmp(mode,"again") || !strcmp(mode,"alias")){
        event(fd,POSIX_FADV_SEQUENTIAL);
        for(unsigned i=0;i<8*M;i+=STEP) check_step(fd,i);
        if(!strcmp(mode,"again")){
            require(!close(fd));
            fd=open_big();
        } else if(!strcmp(mode,"alias")){
            int alias=dup(fd);
            require(alias>=0 && !close(fd));
            fd=alias;
        } else event(fd,POSIX_FADV_NORMAL);
        start=8*M;
    }
    if(!strcmp(mode,"warm"))
        for(unsigned i=0;i<count;i+=STEP) check_step(fd,i);
    int cold=!strcmp(mode,"scatter");
    require(start+count<=END);
    snapshot(fd,start);
    reset(cap);
    unsigned long long cpu=now(CLOCK_PROCESS_CPUTIME_ID), t=now(CLOCK_MONOTONIC),prev=t;
    if(!strcmp(mode,"seq") || !strcmp(mode,"size")){
        event(fd,POSIX_FADV_SEQUENTIAL); events++;
    }
    if(!strcmp(mode,"random")) { event(fd,POSIX_FADV_RANDOM); events++; }
    if(!strcmp(mode,"once")) { event(fd,POSIX_FADV_NOREUSE); events++; }
    for(unsigned i=0;i<count;i+=STEP){
        if(i==16*M && !strcmp(mode,"late")) {
            event(fd,POSIX_FADV_SEQUENTIAL);
            events++;
        }
        check_step(fd,cold?((i/STEP)*997%(END/STEP))*STEP:start+i);
        if((i+STEP)%M==0 || i+STEP==count){
            unsigned long long next=now(CLOCK_MONOTONIC);
            dt[i/M]=next-prev;
            prev=next;
        }
    }
    cpu=now(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    if(start+count==END) require(pread(fd,buf,1,END)==0);
    snapshot(fd,start+count);
    require(!close(fd));
    printf("TIMING %u %llu %llu %u\n",count,prev-t,cpu,events);
    printf("STEPS");
    for(unsigned i=0;i<(count+M-1)/M;i++) printf(" %llu",dt[i]);
    puts("");
    printf("LOCAL %s %u %u OK\n",mode,STEP,count);
    return 0;
}
