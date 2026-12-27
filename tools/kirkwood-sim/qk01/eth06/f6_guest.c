// SPDX-License-Identifier: GPL-3.0-or-later
/* QK-TCP alternate PID 1, private serial and fd pair only. */
#define main original_qk_main
#include "qk_tcp/endpoint.c"
#undef main

static void step(void) {
    unsigned n;
    CHECK(scanf("%u",&n)==1 && n==1);
}
static const char *names[] = {"DelayedACKLost", "TCPDSACKOldSent",
                            "TCPDSACKOfoSent", "DelayedACKs", "DelayedACKLocked"};
static void drain(int fd) {
    int pending;
    do {
        CHECK(!ioctl(fd,TIOCOUTQ,&pending));
        if (pending) usleep(1000);
    } while (pending);
}
static void flow(int side, unsigned port, unsigned prefix, unsigned defer) {
    int fd=socket(AF_INET,SOCK_STREAM,0), one=1, zero=0;
    struct sockaddr_in dst=addr(1,port);
    CHECK(fd>=0 && prefix>0 && prefix<65536 && port>=10001 && port<11000);
    if (side) {
        CHECK(!bind(fd,(struct sockaddr *)&dst,sizeof dst) && !listen(fd,1));
        puts("LISTEN");
        int srv=fd;
        fd=accept(srv,NULL,NULL);
        CHECK(fd>=0);
        close(srv);
    } else {
        CHECK(!connect(fd,(struct sockaddr *)&dst,sizeof dst));
        CHECK(!setsockopt(fd,IPPROTO_TCP,TCP_NODELAY,&one,sizeof one));
    }
    uint64_t start=ns();
    for (unsigned i=0;i<9;i++) {
        unsigned amount=i==8?prefix:65536;
        if (side) {
            CHECK(recv(fd,buf,amount,MSG_WAITALL)==(ssize_t)amount);
            CHECK(!memcmp(buf,expected,amount));
        } else {
            uint64_t due=start+15625000ULL*i;
            struct timespec when={due/1000000000ULL,due%1000000000ULL};
            CHECK(!clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&when,NULL));
            CHECK(send(fd,expected,amount,MSG_NOSIGNAL)==(ssize_t)amount);
        }
    }
    if (!side) {
        drain(fd);
        struct tcp_info info;
        socklen_t len=sizeof info;
        CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&info,&len));
        printf("DRAIN %u\n",info.tcpi_total_retrans);
        step();
        /* Separate writes with no intermediate wait. TCP may still coalesce. */
        if (prefix<65160)
            CHECK(send(fd,expected+prefix,65160-prefix,MSG_NOSIGNAL)==65160-(ssize_t)prefix);
        CHECK(send(fd,expected+65160,376,MSG_NOSIGNAL)==376);
        step();
        drain(fd);
        len=sizeof info;
        CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&info,&len));
        printf("TX %u %u\n",info.tcpi_snd_mss,info.tcpi_total_retrans);
    } else {
        puts("PREFIX");
        step();
        if (defer) CHECK(!setsockopt(fd,IPPROTO_TCP,TCP_QUICKACK,&zero,sizeof zero));
        unsigned long before[5];
        for (int i=0;i<5;i++) before[i]=counter(names[i]);
        puts("ARMED");
        step();
        int n;
        CHECK(!ioctl(fd,FIONREAD,&n) && n==65536-(int)prefix);
        unsigned long after[5];
        for (int i=0;i<5;i++) after[i]=counter(names[i]);
        CHECK(recv(fd,buf,n,MSG_WAITALL)==n && !memcmp(buf,expected+prefix,n));
        printf("RX");
        for (int i=0;i<5;i++) printf(" %lu",after[i]-before[i]);
        puts("");
    }
    step();
    close(fd);
    puts("CLOSED");
}
int main(void) {
    if (getpid()!=1) return 2;
    setbuf(stdout,NULL);
    CHECK(!mount("sysfs","/sys","sysfs",MS_RDONLY,NULL));
    CHECK(!mount("proc","/proc","proc",0,NULL));
    for (unsigned i=0;i<sizeof expected;i++) expected[i]=(i*73+11)^(i>>8);
    puts("INIT");
    int side;
    CHECK(scanf("%d",&side)==1 && (side==0 || side==1));
    setup(side);
    puts("READY");
    for (;;) {
        unsigned port,prefix,defer;
        CHECK(scanf("%u%u%u",&port,&prefix,&defer)==3);
        flow(side,port,prefix,defer);
    }
}
