/* SPDX-License-Identifier: GPL-2.0 */
/* Guest only. No filesystem writes, only local loopback. */
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <sys/resource.h>
#include <time.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"failure %d errno %d\n",__LINE__,errno); exit(1); } } while (0)
static long long ns(void) {
    struct timespec t;
    CHECK(!clock_gettime(CLOCK_MONOTONIC,&t));
    return t.tv_sec*1000000000LL+t.tv_nsec;
}
static void negative(void) {
    unsigned h[16], start[]={64,0,1,1000}, stop[4]={0};
    unsigned bad[][4]={{0,2,2,1},{0,0,1,1},{512,0,1,1},{4,0,2,20},{1,1,1,10},
                       {8,65536,1,1},{1,0,65536,1},{1,0,0,10},{1,0,1,30001}};
    int fd=open("/proc/revival_hr",O_RDWR);
    CHECK(fd>=0);
    CHECK(open("/proc/revival_hr",O_RDWR)<0 && errno==EBUSY);
    CHECK(read(fd,h,64)<0 && errno==ENODATA);
    CHECK(write(fd,stop,16)<0 && errno==ENODATA);
    for (int i=0;i<9;i++) CHECK(write(fd,bad[i],16)<0 && errno==EINVAL);
    CHECK(write(fd,start,15)<0 && errno==EINVAL);
    CHECK(write(fd,start,16)==16);
    CHECK(write(fd,start,16)<0 && errno==EBUSY);
    CHECK(read(fd,h,64)<0 && errno==EBUSY);
    usleep(30000);
    CHECK(write(fd,stop,16)==16 && read(fd,h,64)==64);
    CHECK(h[5]==1 && h[6]>0 && h[7]==1);
    CHECK(!close(fd));
    fd=open("/proc/revival_hr",O_RDWR);
    start[2]=16; start[3]=30;
    CHECK(write(fd,start,16)==16);
    usleep(150000);
    CHECK(read(fd,h,64)==64 && h[7]==2);
    CHECK(!close(fd));
    fd=open("/proc/revival_hr",O_RDWR);
    CHECK(write(fd,start,16)==16 && !close(fd));
    fd=open("/proc/revival_hr",O_RDWR);
    CHECK(fd>=0 && read(fd,h,64)<0 && errno==ENODATA && !close(fd));
    unsigned bare[] = {0,2,1,20};
    fd=open("/proc/revival_hr",O_RDWR);
    CHECK(fd>=0 && write(fd,bare,16)==16);
    usleep(150000);
    CHECK(read(fd,h,64)==64 && h[1]==2 && !h[2] && h[3]==2 &&
          !h[5] && !h[6] && h[7]==2 && !close(fd));
    puts("PASS negative");
}
static unsigned char in[65536],out[65536];
int main(int argc, char **argv) {
    int one=1, status, s, client, server;
    struct sockaddr_in local={ .sin_family=AF_INET, .sin_port=htons(45188),
                              .sin_addr.s_addr=htonl(INADDR_LOOPBACK) };
    alarm(20);
    if (argc>1 && !strcmp(argv[1],"fault")) {negative();return 0;}
    s=socket(AF_INET,SOCK_STREAM,0);
    CHECK(s>=0 && !setsockopt(s,SOL_SOCKET,SO_REUSEADDR,&one,sizeof(one)));
    CHECK(!bind(s,(void*)&local,sizeof(local)) && !listen(s,1));
    for (unsigned i=0;i<sizeof(out);i++) out[i]=(i*31+i/256)&255;
    long long t=ns();
    pid_t pid=fork();
    CHECK(pid>=0);
    if (!pid) {
        client=socket(AF_INET,SOCK_STREAM,0);
        CHECK(!connect(client,(void*)&local,sizeof(local)));
        for(int i=0;i<64;i++)
            CHECK(recv(client,in,sizeof(in),MSG_WAITALL)==sizeof(in) && !memcmp(in,out,sizeof(in)));
        CHECK(!read(client,in,1) && !close(client));
        _exit(0);
    }
    server=accept(s,NULL,NULL);
    CHECK(server>=0);
    if (argc>1 && !strcmp(argv[1],"burst")) {
        struct iovec vec[64];
        int buf = 4194304;
        CHECK(!setsockopt(server,SOL_SOCKET,SO_SNDBUF,&buf,sizeof(buf)));
        for(int i=0;i<64;i++) vec[i]=(struct iovec){out,sizeof(out)};
        CHECK(writev(server,vec,64)==64*sizeof(out));
    } else for(int i=0;i<64;i++) CHECK(write(server,out,sizeof(out))==sizeof(out));
    CHECK(!shutdown(server,SHUT_WR) && !close(server) && !close(s));
    CHECK(waitpid(pid,&status,0)==pid && !status);
    long long wall=ns()-t;
    struct rusage a,b;
    CHECK(!getrusage(RUSAGE_SELF,&a) && !getrusage(RUSAGE_CHILDREN,&b));
    printf("TRANSFER %lld %ld %ld %ld\n",wall,(a.ru_utime.tv_sec+b.ru_utime.tv_sec)*1000000L+a.ru_utime.tv_usec+b.ru_utime.tv_usec,
           (a.ru_stime.tv_sec+b.ru_stime.tv_sec)*1000000L+a.ru_stime.tv_usec+b.ru_stime.tv_usec,a.ru_maxrss);
}
