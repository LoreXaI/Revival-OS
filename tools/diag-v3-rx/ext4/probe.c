/* Guest only. Unique word per position across both writes. */
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"PROBE-FAIL %d errno=%d\n",__LINE__,errno); return 1; } } while (0)
#define PREFIX (16u*1024*1024+37)
#define SUFFIX (256u*1024+17)
#define CHUNK (1024*1024)
static uint32_t expected[CHUNK/4+1];
static unsigned char observed[CHUNK];

int main(int argc, char **argv)
{
    struct statfs s;
    struct stat file;
    CHECK(argc==2 && !access("/mnt/guest.sh",R_OK) && !statfs(".",&s));
    if (!strcmp(argv[1],"storage")) {
        CHECK(s.f_type==0xef53 && s.f_bsize==4096);
        puts("BLOCK4096 OK"); return 0;
    }
    int first = !strcmp(argv[1],"prefix"), tail = !strcmp(argv[1],"tail");
    int verify = !strcmp(argv[1],"verify"), recovered = !strcmp(argv[1],"recovered");
    CHECK((first || tail || verify || recovered) && s.f_type==((first||tail)?0x6969:0xef53));
    int fd=open("out",(first||tail)?O_WRONLY:O_RDONLY);
    CHECK(fd>=0 && !fstat(fd,&file));
    CHECK(S_ISREG(file.st_mode) && (file.st_mode&0777)==0600 && file.st_uid!=0 && file.st_gid!=0);
    if(first) CHECK(!file.st_size);
    if(tail || verify) CHECK(file.st_size==PREFIX);
    if(recovered) CHECK(file.st_size>=PREFIX && file.st_size<=PREFIX+SUFFIX);
    unsigned end=recovered?(unsigned)file.st_size:tail?PREFIX+SUFFIX:PREFIX;
    for(unsigned off=tail?PREFIX:0; off<end;) {
        unsigned n=end-off>CHUNK?CHUNK:end-off;
        for(unsigned j=0;j<(n+(off&3)+3)/4;j++)
            expected[j]=((off/4+j)*2654435761u)^0xda20035fu;
        unsigned char *p=(unsigned char *)expected+(off&3);
        if(first || tail) CHECK(pwrite(fd,p,n,off)==(ssize_t)n);
        else {
            CHECK(pread(fd,observed,n,off)==(ssize_t)n);
            CHECK(!memcmp(p,observed,n));
        }
        off+=n;
    }
    if(tail) {
        printf("CUT-READY prefix=%u tail=%u\n",PREFIX,SUFFIX);
        CHECK(!fflush(stdout));
        for (;;) pause();
    }
    if(first) CHECK(!fsync(fd));
    else CHECK(pread(fd,observed,1,end)==0);
    CHECK(!close(fd));
    printf("PROBE %s %u OK\n",argv[1],end);
    return 0;
}
