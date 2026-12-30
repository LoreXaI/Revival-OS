/* Only inside the private guest. No create permission or truncation required. */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <sys/stat.h>
#define M (1u<<20)
#define READLEN (32*M+137)
#define WRITELEN (2*M+137)
#define check(x) do { if(!(x)) { perror(#x);return 1; } } while(0)
static unsigned char ref[8*M],buf[1*M];
int main(int argc,char **argv){
    check(argc==2 && !access("/mnt/guest.sh",R_OK));
    int p=open("/mnt/payload",O_RDONLY);
    check(p>=0 && read(p,ref,sizeof(ref))==(ssize_t)sizeof(ref) && close(p)==0);
    int init=!strcmp(argv[1],"prepare");
    int wr=!strcmp(argv[1],"send");
    int rd=!strcmp(argv[1],"read");
    int verify=!strcmp(argv[1],"verify");
    check(init||wr||rd||verify);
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
