// SPDX-License-Identifier: GPL-3.0-or-later
// Functional controls on Linux host. Only an unlinked, freshly written fixture.
// Forecast with 4 KiB pages and MADV_RANDOM on one aligned 1 MiB mapping:
// historical access pattern 2 distinct pages, page stepping 256.
// A 4 KiB prefix may leave speculative pages resident after sendfile.
// mincore does not indicate reads, completion latency or service throughput.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/sendfile.h>
#include <sys/socket.h>
#include <unistd.h>

enum { PAGE=4096, BLOCK=256*PAGE, SIZE=8*BLOCK };
static unsigned char expected(int offset)
{
    return (offset/PAGE * 31 + offset%PAGE * 3 + offset/BLOCK) & 255;
}

static void check(int ok, const char *why)
{
    if (!ok) {
        if (errno) perror(why);
        else fprintf(stderr, "%s\n",why);
        exit(1);
    }
}

static int resident(unsigned char *p, int length)
{
    unsigned char vector[SIZE/PAGE];
    int count=0;
    check(mincore(p, length, vector) == 0, "mincore");
    for (int i=0; i<length/PAGE; i++) count+=vector[i] & 1;
    return count;
}

static void advice(int fd, int offset, int len, int flag)
{
    errno=posix_fadvise(fd, offset, len, flag);
    check(errno==0, "fadvise");
}

static void run(int step, int random, int mode)
{
    char name[]="mc-XXXXXXXX";
    unsigned char data[PAGE];
    int fd=mkstemp(name);
    check(fd>=0, "mkstemp");
    check(unlink(name)==0, "unlink");
    for (int pos=0; pos<SIZE; pos+=PAGE) {
        for (int i=0; i<PAGE; i++) data[i]=expected(pos+i);
        check(write(fd, data, PAGE)==PAGE, "write");
    }
    check(fdatasync(fd)==0, "fdatasync");
    advice(fd,0,SIZE,POSIX_FADV_DONTNEED);
    unsigned char *p=mmap(NULL,SIZE,PROT_READ,MAP_SHARED,fd,0);
    check(p!=MAP_FAILED, "mmap");
    int cold=resident(p,SIZE);
    check(!cold, "not cold");
    if (mode==0) {
        if (random) check(madvise(p,BLOCK,MADV_RANDOM)==0, "random");
        if (step==2) check(madvise(p,BLOCK,MADV_WILLNEED)==0, "willneed");
        else {
            volatile unsigned char sink;
            for (int i=0; i<BLOCK; i+=PAGE) sink=p[step ? i : 0];
            sink=p[BLOCK-1];
            check(sink==expected(BLOCK-1), "tail");
        }
    } else {
        // Small verified prefix through a local socket. No TCP, no peer.
        int pair[2];
        check(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0, "socketpair");
        if (step==1) advice(fd,0,0,POSIX_FADV_SEQUENTIAL);
        if (step==2) advice(fd,0,BLOCK,POSIX_FADV_WILLNEED);
        off_t off=0;
        for (int pos=0; pos<mode*PAGE; pos+=PAGE) {
            check(sendfile(pair[0],fd,&off,PAGE)==PAGE, "sendfile");
            check(recv(pair[1],data,PAGE,MSG_WAITALL)==PAGE, "recv");
            for (int i=0; i<PAGE; i++)
                check(data[i]==expected(pos+i), "range");
        }
        check(close(pair[0])==0 && close(pair[1])==0, "socket close");
    }
    check(usleep(50000)==0, "settle");
    int inside=resident(p,BLOCK), total=resident(p,SIZE);
    printf("%d %d %d %d %d %d\n", mode,step,random,cold,inside,total);
    for (int i=0; i<SIZE; i++) check(p[i]==expected(i), "integrity");
    check(munmap(p,SIZE)==0 && close(fd)==0, "finish");
}

int main(int argc, char **argv)
{
    check(sysconf(_SC_PAGESIZE)==PAGE && argc==2, "usage: probe SCRATCH");
    check(chdir(argv[1])==0, "chdir");
    puts("send_pages variant madv_random before first_MiB_pages total_pages");
    for (int reverse=0; reverse<2; reverse++) {
        for (int i=0; i<3; i++) {
            int v=reverse ? 2-i : i;
            run(v,1,0);
            run(v,0,0);
            run(v,0,1);
            run(v,0,256);
        }
    }
    return 0;
}
