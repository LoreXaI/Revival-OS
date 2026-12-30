/* ARM926 only. Distinct position, file and generation in every full word. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"PROBE-FAIL %d errno=%d\n",__LINE__,errno); return 1; } } while (0)
#define CHUNK (1024*1024u)
#define FULL (16*CHUNK+37)
#define RPC (256*1024u)
static uint32_t expected[CHUNK/4] __attribute__((aligned(4096)));
static unsigned char observed[CHUNK];

int main(int argc, char **argv)
{
    struct statfs s;
    struct stat file;
    CHECK(argc >= 2 && !access("/mnt/guest.sh",R_OK) && !statfs(".",&s));
    if (!strcmp(argv[1],"storage")) {
        CHECK(s.f_type==0xef53 && s.f_bsize==4096);
        puts("BLOCK4096 OK"); return 0;
    }
    CHECK(argc==3);
    int send=!strcmp(argv[1],"send"), other=!strcmp(argv[2],"other");
    int first=!strcmp(argv[2],"first"), rewrite=!strcmp(argv[2],"rewrite");
    int eio=!strcmp(argv[2],"eio");
    CHECK((send || !strcmp(argv[1],"verify")) && (first || rewrite || other || eio));
    CHECK(s.f_type==0x6969 || (!send && s.f_type==0xef53));
    int fd=open(other?"other":"out",send?(O_WRONLY|(eio?O_DIRECT:0)):O_RDONLY);
    CHECK(fd>=0 && !fstat(fd,&file));
    CHECK(S_ISREG(file.st_mode) && (file.st_mode&07777)==0600 && file.st_uid!=0 && file.st_gid!=0 && file.st_nlink==1);
    unsigned end=other?RPC:eio?(send?RPC:4096u):FULL;
    CHECK(file.st_size==(send&&!rewrite?0:end));
    unsigned tag=other?3:rewrite?2:1;
    for(unsigned off=0; off<end;) {
        unsigned n=end-off>CHUNK?CHUNK:end-off;
        for(unsigned j=0;j<(n+3)/4;j++)
            expected[j]=((tag<<24)|(off/4+j))*2654435761u^0xda20035fu;
        if(send) {
            ssize_t rc=pwrite(fd,expected,n,off);
            if(eio) {
                int err=errno;
                printf("DIRECT rc=%ld errno=%d\n",(long)rc,rc==-1?err:0);
                CHECK(rc==-1 && err==EIO);
            } else CHECK(rc==(ssize_t)n);
        } else {
            CHECK(pread(fd,observed,n,off)==(ssize_t)n);
            CHECK(!memcmp(expected,observed,n));
        }
        off+=n;
    }
    if(!send) CHECK(pread(fd,observed,1,end)==0);
    if(send&&!eio) CHECK(!fsync(fd));
    CHECK(!close(fd));
    printf("PROBE %s %s %u OK\n",argv[1],argv[2],end);
    return 0;
}
