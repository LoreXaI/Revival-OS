/* SPDX-License-Identifier: GPL-3.0-or-later
 * ASYM-01. Synthetic stream of ETH-06 84a on an already connected TCP fd.
 * No bind, connect, persistent files or changes to network settings.
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#define BLOCK 65536U
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "VETO %d\n", __LINE__); exit(2); } } while (0)
typedef unsigned long long ull;
static unsigned char expected[BLOCK], received[BLOCK];
static ull marks[4096];

static ull ns(clockid_t id) {
    struct timespec t;
    CHECK(!clock_gettime(id,&t));
    return (ull)t.tv_sec*1000000000+t.tv_nsec;
}
static ull us(struct timeval t) { return (ull)t.tv_sec*1000000+t.tv_usec; }

/* Same sequence and two block markers as endpoint.c, lines 159-169. */
static void fixture(void) {
    uint32_t x=0x45106;
    for (unsigned i=0;i<BLOCK;i+=4) {
        x^=x<<13; x^=x>>17; x^=x<<5;
        uint32_t y=htonl(x);
        memcpy(expected+i,&y,4);
    }
}
static void row(unsigned char *p, unsigned seq) {
    uint32_t a=htonl(seq),b=htonl(~seq);
    memcpy(p,&a,4); memcpy(p+BLOCK-4,&b,4);
}
enum mode { FULL, COPY, TRUNCATE, SPLICE, SCAN, BASE };
int main(int argc, char **argv) {
    static const char *names[]={"full","copy","trunc","splice","scan","base"};
    unsigned mode=0;
    CHECK(argc==3);
    while (mode<6 && strcmp(names[mode],argv[1])) ++mode;
    CHECK(mode<6);
    unsigned mib=!strcmp(argv[2],"1") ? 1 : !strcmp(argv[2],"16") ? 16 :
                 !strcmp(argv[2],"256") ? 256 : 0;
    CHECK(mib);
    const int fd=3;
    int pipefd[2]={-1,-1},sink=-1,cap=0;
    unsigned reads=0,drains=0,shorts=0;
    struct rusage a,b;
    alarm(90);
    fixture();
    memset(received,0xa5,BLOCK);
    if (mode>=SCAN) {
        memcpy(received,expected,BLOCK);
    } else {
        struct sockaddr_in peer;
        socklen_t len=sizeof(peer);
        CHECK(!getpeername(fd,(void *)&peer,&len) && peer.sin_family==AF_INET);
        int proto=0;
        len=sizeof(proto);
        CHECK(!getsockopt(fd,SOL_SOCKET,SO_PROTOCOL,&proto,&len) && proto==IPPROTO_TCP);
        if (mode==SPLICE) {
            CHECK(!pipe2(pipefd,O_CLOEXEC));
            cap=fcntl(pipefd[0],F_GETPIPE_SZ);
            CHECK(cap>0);
            sink=open("/dev/null",O_WRONLY|O_CLOEXEC);
            CHECK(sink>=0);
        }
    }
    if (mode<SCAN) {
        struct pollfd s={.fd=fd,.events=POLLIN};
        CHECK(poll(&s,1,0)==0);
    }
    memset(marks,0,sizeof marks);
    CHECK(!getrusage(RUSAGE_SELF,&a));
    ull cpu=ns(CLOCK_PROCESS_CPUTIME_ID),start=ns(CLOCK_MONOTONIC),first=0;
    CHECK(write(STDOUT_FILENO,"ARMED\n",6)==6);
    for (unsigned i=0;i<mib*16;i++) {
        if (i%16==0) {
            struct pollfd p={.fd=STDIN_FILENO,.events=POLLIN};
            CHECK(poll(&p,1,0)==0);
        }
        row(expected,i+1);
        if (mode>=SCAN) {
            row(received,i+1);
            __asm__ volatile("" ::: "memory");
        } else {
            size_t used=0;
            while (used<BLOCK) {
                ssize_t n;
                do {
                    ++reads;
                    if (mode==SPLICE)
                        n=splice(fd,NULL,pipefd[1],NULL,BLOCK-used,0);
                    else
                        n=recv(fd,received+used,BLOCK-used,mode==TRUNCATE ? MSG_TRUNC:0);
                } while (n<0 && errno==EINTR);
                CHECK(n>0 && (size_t)n<=BLOCK-used);
                if (!first) first=ns(CLOCK_MONOTONIC);
                shorts+=(size_t)n<BLOCK-used;
                if (mode==SPLICE) {
                    ssize_t left=n;
                    while (left) {
                        ++drains;
                        ssize_t d=splice(pipefd[0],NULL,sink,NULL,left,0);
                        if (d<0 && errno==EINTR) continue;
                        CHECK(d>0 && d<=left);
                        left-=d;
                    }
                }
                used+=n;
            }
        }
        if (mode==FULL || mode==SCAN)
            CHECK(!memcmp(expected,received,BLOCK));
        marks[i]=ns(CLOCK_MONOTONIC);
    }
    ull active=ns(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    CHECK(!getrusage(RUSAGE_SELF,&b));
    if (mode<SCAN) {
        unsigned char extra;
        CHECK(recv(fd,&extra,1,0)==0);
        if (mode==SPLICE)
            CHECK(!close(pipefd[0]) && !close(pipefd[1]) && !close(sink));
    }
    unsigned changed=0;
    if (mode==TRUNCATE)
        for (unsigned i=0;i<BLOCK;i++) changed+=received[i]!=0xa5;
    printf("{\"mode\":\"%s\",\"mib\":%u,\"verified\":%s,\"reads\":%u,"
           "\"shorts\":%u,\"drains\":%u,\"pipe_B\":%d,\"changed_B\":%u,"
           "\"cpu_ns\":%llu,\"user_us\":%llu,\"system_us\":%llu,"
           "\"first_ns\":%llu,\"elapsed_ns\":%llu,\"majflt\":%ld,\"gaps_ns\":[",
           names[mode],mib,mode==FULL?"true":"false",reads,shorts,drains,cap,changed,
           active,us(b.ru_utime)-us(a.ru_utime),us(b.ru_stime)-us(a.ru_stime),
           first?first-start:0,marks[mib*16-1]-start,b.ru_majflt-a.ru_majflt);
    for(unsigned i=1;i<mib*16;i++) printf("%s%llu",i==1?"":",",marks[i]-marks[i-1]);
    puts("]}");
    CHECK(!fflush(stdout));
    return 0;
}
