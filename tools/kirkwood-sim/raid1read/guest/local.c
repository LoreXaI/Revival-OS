/* Only the synthetic ARM926 fixture. Mark both sector sequence and offset. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#define M (1u<<20)
#define END (264*M)
static uint32_t buf[M/4], ref[M/4];
static void require(int ok) { if (!ok) { perror("LOCAL"); exit(1); } }
static void control(const char *path,const char *s){
    int f=open(path,O_WRONLY);
    require(f>=0 && write(f,s,strlen(s))==(ssize_t)strlen(s) && !close(f));
}
static void fill(unsigned off, unsigned bytes) {
    for(unsigned i=0;i<bytes/4;i++)
        ref[i]=((off/4+i)*2654435761u)^0x5aa5c39eu;
}
int main(int argc,char **argv){
    require(argc==4 && !access("/mnt/guest.sh",R_OK));
    int seed=!strcmp(argv[1],"seed"), old=!strcmp(argv[1],"old");
    int will=!strcmp(argv[1],"will"), stop=!strcmp(argv[1],"stop");
    unsigned step=atoi(argv[2])*1024u, limit=stop?13*M:atoi(argv[3])*M;
    require(step && step<=M && limit<=END && !(limit%step));
    int fd=open("/tmp/data/big",seed?O_WRONLY:O_RDONLY);
    require(fd>=0);
    if(old) control("/sys/block/md0/queue/read_ahead_kb","1024");
    if(will) for(unsigned i=0;i<8;i++)
        require(posix_fadvise(fd,i*M,M,POSIX_FADV_WILLNEED)==0);
    for(unsigned i=0;i<limit;i+=step){
        if(will && i && i%M==0 && i+7*M<limit)
            require(posix_fadvise(fd,i+7*M,M,POSIX_FADV_WILLNEED)==0);
        fill(i,step);
        if(seed) require(write(fd,ref,step)==(ssize_t)step);
        else require(read(fd,buf,step)==(ssize_t)step && !memcmp(buf,ref,step));
    }
    if(seed) require(!fsync(fd));
    if(!seed && limit==END) require(read(fd,buf,1)==0);
    if(stop){
        unsigned offsets[]={64*M-2049,128*M-1,192*M-4095,END-4096};
        for(unsigned j=0;j<4;j++){
            unsigned at=offsets[j],aligned=at&~3u;
            fill(aligned,8192);
            require(pread(fd,buf,4096,at)==4096 &&
                    !memcmp(buf,(char*)ref+at-aligned,4096));
        }
    }
    require(!close(fd));
    printf("LOCAL %s %u %u OK\n",argv[1],step,limit);
    return 0;
}
