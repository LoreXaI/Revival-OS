#include <sys/vfs.h>
/* Only inside the private guest. No create permission or truncation required. */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <time.h>
#include <stdint.h>
static uint64_t now(void){
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)) _exit(14);
    return 1000000000ULL*t.tv_sec+t.tv_nsec;
}
static void ticks(void){
    char row[256];
    FILE *f=fopen("/proc/stat","r");
    if(!f || !fgets(row,sizeof(row),f) || fclose(f)) _exit(15);
    printf("TICKS %s",row);
}
#include <sys/stat.h>
#define M (1u<<20)
#define READLEN (32*M+137)
#define WRITELEN (16*M+37)
#define check(x) do { if(!(x)) { perror(#x);return 1; } } while(0)
static unsigned char ref[8*M],buf[1*M];
int main(int argc,char **argv){
    check((argc==2||argc==3) && !access("/mnt/guest.sh",R_OK));
    if(!strcmp(argv[1],"storage")){
        struct statfs s;
        check(!statfs(".",&s) && s.f_type==0xef53 && s.f_bsize==4096);
        puts("BLOCK4096 OK");
        return 0;
    }
    int p=open("/mnt/payload",O_RDONLY);
    check(p>=0 && read(p,ref,sizeof(ref))==(ssize_t)sizeof(ref) && close(p)==0);
    int init=!strcmp(argv[1],"prepare");
    int wr=!strcmp(argv[1],"send");
    int rd=!strcmp(argv[1],"read");
    int verify=!strcmp(argv[1],"verify");
    check(init||wr||rd||verify);
    if(argc==3 && !strcmp(argv[2],"rewrite"))
        for(unsigned j=0;j<sizeof(ref);j++) ref[j]^=0xa5;
    if(wr) ticks();
    uint64_t begin=now();
    int fd=open(init||rd?"in":"out",init?O_WRONLY|O_EXCL|O_CREAT:wr?O_WRONLY:O_RDONLY,0440);
    check(fd>=0);
    unsigned target=rd||init?READLEN:WRITELEN;
    for(unsigned i=0;i<target;) {
        unsigned n=target-i;
        if(n>M)n=M;
        unsigned char *src=ref+(i%sizeof(ref));
        if(init||wr) check(write(fd,src,n)==(ssize_t)n);
        else {
            check(read(fd,buf,n)==(ssize_t)n);
            check(!memcmp(src,buf,n));
        }
        i+=n;
    }
    if(wr||init) check(fsync(fd)==0);
    else check(read(fd,buf,1)==0);
    check(close(fd)==0);
    if(wr){
        uint64_t ns=now()-begin;
        ticks();
        printf("WRITE_NS %llu\n",(unsigned long long)ns);
    }
    if(rd){
        const char *names[]={"in","missing"};
        for(unsigned j=0;j<2;j++){
            errno=0;
            int deny=open(names[j],O_WRONLY|(j?O_CREAT|O_EXCL:0),0600);
            check(deny==-1 && (errno==EACCES||errno==EPERM));
        }
    }
    printf("PROBE %s %u OK\n",argv[1],target);
    return 0;
}
