// SPDX-License-Identifier: GPL-3.0-or-later
/* QK-TCP, PID 1 only. One fixed HTTP/1.1 resource on an isolated guest link. */
#include <errno.h>
#include <fcntl.h>
#include <linux/sock_diag.h>
#include <poll.h>

static const char get[]="GET /fixture.bin HTTP/1.1\r\nHost: fixture.invalid\r\nConnection: close\r\n\r\n";
static const char reply[]="HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\n"
    "Content-Length: 4194304\r\nConnection: close\r\n\r\n";
static unsigned char expected[65536], buf[65536];

static unsigned ceiling(unsigned newval) {
    const char *path="/proc/sys/net/core/wmem_max";
    if(newval){
        FILE *f=fopen(path,"w");
        CHECK(f && fprintf(f,"%u\n",newval)>0 && !fclose(f));
    }
    unsigned v;
    FILE *f=fopen(path,"r");
    CHECK(f && fscanf(f,"%u",&v)==1 && !fclose(f));
    return v;
}

struct state {
    uint32_t mem[SK_MEMINFO_VARS];
    union { struct tcp_info info; unsigned char data[512]; } tcp;
    socklen_t sl;
    uint64_t stamp;
};
static struct state observe(int fd) {
    struct state x={0};
    socklen_t m=sizeof x.mem;
    CHECK(!getsockopt(fd,SOL_SOCKET,SO_MEMINFO,x.mem,&m) && m==sizeof x.mem);
    x.sl=sizeof x.tcp;
    CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&x.tcp,&x.sl) && x.sl>=228);
    x.stamp=ns();
    return x;
}
static void archive(unsigned side,unsigned port,unsigned i,struct state *x,uint64_t t0){
    printf("WEB %u %u %u %llu MEM",side,port,i,(unsigned long long)(x->stamp-t0));
    for(unsigned j=0;j<SK_MEMINFO_VARS;j++) printf(" %u",x->mem[j]);
    printf(" TCP ");
    for(unsigned j=0;j<x->sl;j++) printf("%02x",x->tcp.data[j]);
    puts("");
}
static void match(int fd,const char *s,size_t n) {
    CHECK(recv(fd,buf,n,MSG_WAITALL)==(ssize_t)n && !memcmp(buf,s,n));
}
static void transfer(int side, int client, unsigned port, unsigned size, unsigned count,
                     unsigned rate,unsigned writes,int load,unsigned idx) {
    CHECK(side==client && idx<8 && size==65536 && count==64 && writes==1 &&
          !rate && !load && sysconf(_SC_CLK_TCK)==100);
    int fixed=idx&1, splice=idx&2, async=idx&4;
    int input=-1, fd=socket(AF_INET,SOCK_STREAM,0);
    CHECK(fd>=0);
    unsigned old=0, cap=0, restored=0;
    if(!client){
        input=memfd_create("object",MFD_CLOEXEC);
        CHECK(input>=0);
        for(unsigned i=0;i<count;i++){
            memcpy(expected,&i,sizeof i);
            CHECK(write(input,expected,size)==(ssize_t)size);
        }
        old=ceiling(0);
        cap=ceiling(1048576);
        CHECK(cap==1048576);
        struct sockaddr_in local=addr(side,port);
        CHECK(!bind(fd,(struct sockaddr *)&local,sizeof local) && !listen(fd,1));
        puts("LISTEN");
        int srv=fd;
        fd=accept(srv,NULL,NULL);
        CHECK(fd>=0 && !close(srv));
        if(fixed){
            unsigned req=1048576;
            CHECK(!setsockopt(fd,SOL_SOCKET,SO_SNDBUF,&req,sizeof req));
        }
    } else {
        struct sockaddr_in a=addr(1-side,port);
        CHECK(!connect(fd,(struct sockaddr *)&a,sizeof a));
    }
    unsigned long probes=counter("TCPLossProbes"),before[5],ca[8],cb[8];
    for(unsigned i=0;i<5;i++) before[i]=net(i);
    uint64_t t0=ns(),marks[64];
    struct state st[3];
    st[0]=observe(fd);
    if(!client) {
        CHECK(!fixed || st[0].mem[SK_MEMINFO_SNDBUF]==2097152);
        match(fd,get,sizeof get-1);
    }
    unsigned calls=0,reads=0,partial=0,waits=0;
    clock_row(ca);
    uint64_t cpu=cpu_time(), start=ns();
    if(client) {
        CHECK(send(fd,get,sizeof get-1,MSG_NOSIGNAL)==sizeof get-1);
        match(fd,reply,sizeof reply-1);
    } else {
        CHECK(send(fd,reply,sizeof reply-1,MSG_NOSIGNAL|MSG_MORE)==sizeof reply-1);
        if(async) CHECK(!fcntl(fd,F_SETFL,O_NONBLOCK));
    }
    uint64_t header=ns()-start;
    for(unsigned i=0;i<count;i++){
        off_t pos=i*size;
        if(!client && !splice) {
            CHECK(pread(input,buf,size,pos)==(ssize_t)size);
            reads++;
        }
        for(unsigned off=0;off<size;){
            unsigned n=size-off;
            ssize_t k;
            if(client) k=recv(fd,buf+off,n,MSG_WAITALL);
            else if(splice) k=sendfile(fd,input,&pos,n);
            else k=write(fd,buf+off,n);
            calls++;
            if(k<0){
                CHECK(!client && async && errno==EAGAIN);
                struct pollfd p={.fd=fd,.events=POLLOUT};
                CHECK(poll(&p,1,3000)==1 && (p.revents&POLLOUT));
                waits++;
                continue;
            }
            CHECK(k>0 && (unsigned)k<=n);
            if((unsigned)k<n) partial++;
            off+=k;
        }
        if(client){
            memcpy(expected,&i,sizeof i);
            CHECK(!memcmp(buf,expected,size));
        }
        marks[i]=ns()-start;
    }
    uint64_t end=ns();
    st[1]=observe(fd);
    if(!client){
        if(async) CHECK(!fcntl(fd,F_SETFL,0));
        CHECK(!shutdown(fd,SHUT_WR));
    }
    CHECK(recv(fd,buf,1,0)==0);
    if(client) CHECK(!shutdown(fd,SHUT_WR));
    uint64_t drain=ns()-start;
    cpu=cpu_time()-cpu;
    clock_row(cb);
    st[2]=observe(fd);
    unsigned long after[5];
    for(unsigned i=0;i<5;i++) after[i]=net(i);
    probes=counter("TCPLossProbes")-probes;
    CHECK(!close(fd));
    if(!client) {
        CHECK(!close(input));
        restored=ceiling(old);
        CHECK(restored==old);
    }
    for(unsigned i=0;i<3;i++) archive(side,port,i,st+i,t0);
    printf("CLOCK %u %u %llu",side,port,(unsigned long long)(start-t0));
    for(unsigned i=0;i<8;i++) printf(" %lu %lu",ca[i],cb[i]);
    puts("");
    struct tcp_info *t=&st[2].tcp.info;
    uint32_t ooo;
    memcpy(&ooo,st[2].tcp.data+224,4);
    printf("RESULT %u %u %u %llu %llu 0 %u %u %llu %u %u %lu %u %u %u",
        port,st[0].tcp.info.tcpi_snd_mss,t->tcpi_snd_mss,
        (unsigned long long)(end-start),(unsigned long long)(end-start-marks[0]),
        calls,t->tcpi_total_retrans,(unsigned long long)t->tcpi_bytes_retrans,
        t->tcpi_data_segs_out,t->tcpi_dsack_dups,probes,ooo,t->tcpi_rtt,t->tcpi_rto);
    for(unsigned i=0;i<5;i++) printf(" %lu",after[i]-before[i]);
    printf(" %u %u %u %u %u %u %llu %llu %llu %u %u",
           old,cap,restored,reads,partial,waits,(unsigned long long)header,
           (unsigned long long)drain,(unsigned long long)cpu,
           (unsigned)(sizeof get-1),(unsigned)(sizeof reply-1));
    for(unsigned i=0;i<8;i++) printf(" %lu",cb[i]-ca[i]);
    for(unsigned i=0;i<3;i++) printf(" %u %u %u",st[i].mem[SK_MEMINFO_SNDBUF],
        st[i].mem[SK_MEMINFO_WMEM_QUEUED],st[i].tcp.info.tcpi_notsent_bytes);
    for(unsigned i=0;i<count;i++) printf(" %llu",(unsigned long long)marks[i]);
    puts("");
}
