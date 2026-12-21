// SPDX-License-Identifier: GPL-3.0-or-later
/* QK-TCP appliance. Static PID 1 in an isolated ARM926 fixture only. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <linux/tcp.h>
#include <net/if.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { perror(#x); printf("FAILED %d\n", __LINE__); for (;;) pause(); } } while (0)
static uint64_t ns(void) {
    struct timespec t;
    CHECK(!clock_gettime(CLOCK_MONOTONIC, &t));
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static unsigned long counter(const char *field) {
    FILE *f=fopen("/proc/net/netstat","r");
    char names[16384], values[16384], *a=NULL, *b=NULL;
    CHECK(f && fgets(names,sizeof names,f) && fgets(values,sizeof values,f));
    fclose(f);
    char *n=strtok_r(names," \n",&a), *v=strtok_r(values," \n",&b);
    while (n && v) {
        if (!strcmp(n,field)) return strtoul(v,NULL,10);
        n=strtok_r(NULL," \n",&a);
        v=strtok_r(NULL," \n",&b);
    }
    CHECK(0);
    return 0;
}
static unsigned long net(unsigned i) {
    const char *names[]={"/sys/class/net/eth0/statistics/rx_packets",
        "/sys/class/net/eth0/statistics/rx_dropped","/sys/class/net/eth0/statistics/rx_errors",
        "/sys/class/net/eth0/statistics/rx_missed_errors","/sys/class/net/eth0/statistics/rx_fifo_errors"};
    FILE *f=fopen(names[i],"r");
    unsigned long v;
    CHECK(f && fscanf(f,"%lu",&v)==1);
    fclose(f);
    return v;
}
static struct sockaddr_in addr(int side,unsigned port) {
    struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons(port)};
    a.sin_addr.s_addr=htonl(0xc0000201u+side);
    return a;
}
static void setup(int side) {
    int fd=socket(AF_INET,SOCK_DGRAM,0);
    struct ifreq r={.ifr_name="eth0"};
    struct sockaddr_in a=addr(side,0);
    memcpy(&r.ifr_addr,&a,sizeof a);
    CHECK(!ioctl(fd,SIOCSIFADDR,&r));
    a.sin_addr.s_addr=htonl(0xffffff00);
    memcpy(&r.ifr_netmask,&a,sizeof a);
    CHECK(!ioctl(fd,SIOCSIFNETMASK,&r));
    CHECK(!ioctl(fd,SIOCGIFFLAGS,&r));
    r.ifr_flags|=IFF_UP;
    CHECK(!ioctl(fd,SIOCSIFFLAGS,&r));
    CHECK(!ioctl(fd,SIOCGIFMTU,&r) && r.ifr_mtu==1500);
    close(fd);
}
static unsigned char expected[131072], buf[131072];
static void transfer(int side, int tx, unsigned port, unsigned size, unsigned count,
                     unsigned rate, unsigned writes, int load, unsigned pause_ms) {
    unsigned release=size*writes;
    CHECK(size>=1024 && size<=sizeof buf && (writes==1 || writes==2) && release<=sizeof buf);
    CHECK(count && count<=8192 && (rate==0 || rate==4 || rate==8) && port>=10000 && port<20000);
    int fd=socket(AF_INET,SOCK_STREAM,0), child=0;
    struct sockaddr_in a=addr(1-side,port);
    if (!tx) {
        struct sockaddr_in local=addr(side,port);
        CHECK(!bind(fd,(struct sockaddr *)&local,sizeof local) && !listen(fd,1));
        puts("LISTEN");
        int srv=fd;
        fd=accept(srv,NULL,NULL);
        CHECK(fd>=0);
        close(srv);
    } else CHECK(!connect(fd,(struct sockaddr *)&a,sizeof a));
    union { struct tcp_info info; unsigned char data[512]; } u;
    socklen_t len=sizeof u;
    CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&u,&len) && len>=228);
    unsigned mss=u.info.tcpi_snd_mss;
    unsigned long probes=counter("TCPLossProbes");
    unsigned long before[5];
    for (unsigned i=0;i<5;i++) before[i]=net(i);
    if (load) {
        child=fork();
        CHECK(child>=0);
        if (!child) {
            close(fd);
            volatile unsigned x=0;
            for (;;) x=x*1664525u+1013904223u;
        }
    }
    uint64_t start=ns(),lag=0,first=0;
    unsigned calls=0;
    for (unsigned i=0;i<count;i++) {
        memcpy(expected,&i,sizeof i);
        if (tx && rate) {
            uint64_t due=start+(i>=4?pause_ms*1000000ULL:0)+(uint64_t)i*release*1000000000u/(rate*1048576u);
            struct timespec target={due/1000000000u,due%1000000000u};
            if (ns()<due) CHECK(!clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&target,NULL));
            uint64_t late=ns()-due;
            if (late>lag) lag=late;
        }
        for (unsigned j=0;j<writes;j++) {
            for (unsigned off=j*size;off<(j+1)*size;) {
                size_t left=(j+1)*size-off;
                ssize_t k=tx?send(fd,expected+off,left,MSG_NOSIGNAL):recv(fd,buf+off,left,0);
                CHECK(k>0);
                calls++;
                off+=k;
            }
        }
        CHECK(tx || !memcmp(buf,expected,release));
        if (!i) first=ns();
    }
    uint64_t end=ns();
    if (tx) {
        int pending;
        do {
            CHECK(!ioctl(fd,TIOCOUTQ,&pending));
            if (pending) usleep(1000);
            CHECK(ns()-end<5000000000ULL);
        } while (pending);
    }
    if (child) { kill(child,SIGKILL); CHECK(waitpid(child,NULL,0)==child); }
    CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&u,&len) && len>=228);
    uint32_t ooo;
    memcpy(&ooo,u.data+224,4);
    printf("RESULT %u %u %u %llu %llu %llu %u %u %llu %u %u %lu %u %u %u",
           port,mss,u.info.tcpi_snd_mss,(unsigned long long)(end-start),
           (unsigned long long)(end-first),(unsigned long long)lag,calls,u.info.tcpi_total_retrans,
           (unsigned long long)u.info.tcpi_bytes_retrans,u.info.tcpi_data_segs_out,u.info.tcpi_dsack_dups,
           counter("TCPLossProbes")-probes,ooo,u.info.tcpi_rtt,u.info.tcpi_rto);
    for (unsigned i=0;i<5;i++) printf(" %lu",net(i)-before[i]);
    puts("");
    close(fd);
}
int main(void) {
    if (getpid()!=1) return 2;
    setbuf(stdout,NULL);
    CHECK(!mount("sysfs","/sys","sysfs",MS_RDONLY,NULL));
    CHECK(!mount("proc","/proc","proc",0,NULL));
    for (unsigned i=0;i<sizeof expected;i++) expected[i]=(i*73+11)^(i>>8);
    puts("INIT");
    int side,tx,load;
    unsigned port,size,count,rate,writes,pause_ms;
    CHECK(scanf("%d",&side)==1 && (side==0 || side==1));
    setup(side);
    puts("READY");
    for (;;) {
        CHECK(scanf("%d%u%u%u%u%u%d%u",&tx,&port,&size,&count,&rate,&writes,&load,&pause_ms)==8);
        transfer(side,tx,port,size,count,rate,writes,load,pause_ms);
    }
}
