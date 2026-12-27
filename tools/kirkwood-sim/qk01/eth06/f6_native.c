// SPDX-License-Identifier: GPL-3.0-or-later
/* QK-TCP alternate PID 1. Native TCP, one connection at a time. */
#define main original_qk_main
#include "qk_tcp/endpoint.c"
#undef main

static void step(void) {
    unsigned n;
    CHECK(scanf("%u",&n)==1 && n==1);
}
static const char *names[] = {"DelayedACKLost", "TCPDSACKOldSent",
                            "TCPDSACKOfoSent", "DelayedACKs", "DelayedACKLocked",
                            "TCPLossProbes", "TCPLossProbeRecovery", "TCPFastRetrans",
                            "TCPTimeouts", "TCPRetransFail"};
static void drain(int fd) {
    int pending;
    do {
        CHECK(!ioctl(fd,TIOCOUTQ,&pending));
        if (pending) usleep(1000);
    } while (pending);
}

/* UAPI 6.12.119 extends the TCP_INFO provided by the cross headers. */
struct sample { struct tcp_info info; unsigned short rtos; };
static struct sample info(int fd) {
    union { struct tcp_info info; unsigned char data[512]; } u;
    socklen_t len=sizeof u;
    CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&u,&len) && len>=248);
    struct sample result={.info=u.info};
    memcpy(&result.rtos,u.data+240,2);
    return result;
}
static void emit(struct sample s) {
    const struct tcp_info *t=&s.info;
    printf(" %u %u %u %u %u %u %u %u %u %llu %u %u %llu %u %u %u",
        t->tcpi_snd_mss,t->tcpi_rtt,t->tcpi_rttvar,t->tcpi_rto,t->tcpi_unacked,
        t->tcpi_notsent_bytes,t->tcpi_snd_cwnd,t->tcpi_ca_state,t->tcpi_total_retrans,
        t->tcpi_bytes_retrans,t->tcpi_dsack_dups,s.rtos,t->tcpi_bytes_acked,
        t->tcpi_data_segs_out,t->tcpi_retransmits,t->tcpi_options);
}
struct counts { unsigned long mib[10], nic[4]; };
static struct counts counters(void) {
    struct counts c;
    for (int i=0;i<10;i++) c.mib[i]=counter(names[i]);
    for (int i=0;i<4;i++) c.nic[i]=net(i+1);
    return c;
}
static void report(struct counts c) {
    for (int i=0;i<10;i++) printf(" %lu",c.mib[i]);
    for (int i=0;i<4;i++) printf(" %lu",c.nic[i]);
}
/* /proc/net/tcp tr=1 combines RETRANS, REO and LOSS_PROBE. */
static void timer(int fd, unsigned port, unsigned *tr, unsigned long *left) {
    struct sockaddr_in local;
    socklen_t len=sizeof local;
    CHECK(!getsockname(fd,(struct sockaddr *)&local,&len));
    FILE *f=fopen("/proc/net/tcp","r");
    char line[1024];
    unsigned lport,rport,state,k;
    unsigned long t;
    int seen=0;
    CHECK(f);
    while (fgets(line,sizeof line,f)) {
        if (sscanf(line," %*d: %*x:%x %*x:%x %x %*x:%*x %x:%lx",
                   &lport,&rport,&state,&k,&t)==5 &&
            lport==ntohs(local.sin_port) && rport==port && state==1) {
            *tr=k; *left=t; seen++;
        }
    }
    fclose(f);
    CHECK(seen==1);
}
static void flow(int side, unsigned port, unsigned prefix, unsigned read_now, unsigned sample_timer) {
    int fd=socket(AF_INET,SOCK_STREAM,0), one=1;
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
        puts("DRAIN");
        step();
        struct counts start_count=counters();
        struct sample pre=info(fd);
        CHECK(!pre.info.tcpi_unacked && !pre.info.tcpi_notsent_bytes);
        if (prefix<65160)
            CHECK(send(fd,expected+prefix,65160-prefix,MSG_NOSIGNAL)==65160-(ssize_t)prefix);
        CHECK(send(fd,expected+65160,376,MSG_NOSIGNAL)==376);
        uint64_t ts=ns();
        struct sample sent=info(fd);
        unsigned tr=0;
        unsigned long left=0;
        if (sample_timer) timer(fd,port,&tr,&left);
        uint64_t span=ns()-ts;
        step();
        drain(fd);
        struct sample post=info(fd);
        struct counts end_count=counters();
        printf("TX %u %lu %llu",tr,left,(unsigned long long)span);
        emit(pre); emit(sent); emit(post);
        report(start_count); report(end_count);
        puts("");
    } else {
        puts("PREFIX");
        step();
        struct counts start_count=counters();
        int n=65536-(int)prefix;
        puts("ARMED");
        if (read_now) CHECK(recv(fd,buf,n,MSG_WAITALL)==n);
        step();
        struct counts end_count=counters();
        if (!read_now) CHECK(recv(fd,buf,n,MSG_WAITALL)==n);
        CHECK(!memcmp(buf,expected+prefix,n));
        printf("RX");
        report(start_count); report(end_count);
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
        unsigned port,prefix,read_now,sample_timer;
        CHECK(scanf("%u%u%u%u",&port,&prefix,&read_now,&sample_timer)==4);
        flow(side,port,prefix,read_now,sample_timer);
    }
}
