/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Compiled as PID 1 inside the isolated QK-TCP pair. */
#include <poll.h>
#include <errno.h>
#include <linux/sock_diag.h>
#include <linux/sockios.h>
#define MIB 1048576u
#define BLOCK (MIB+136)
static unsigned char expected[BLOCK], buf[BLOCK];
static unsigned keys[3], top, original[3], initial;
static const char *path="/proc/sys/net/ipv4/tcp_wmem";
static const char *maxpath="/proc/sys/net/core/wmem_max";
static void configure(unsigned start) {
    FILE *f=fopen(path,"w");
    CHECK(f && fprintf(f,"%u %u %u\n",original[0],start,top)>0 && !fclose(f));
    f=fopen(path,"r");
    CHECK(f && fscanf(f,"%u%u%u",keys,keys+1,keys+2)==3 && !fclose(f));
    CHECK(keys[0]==original[0] && keys[1]==start && keys[2]==top);
}
static unsigned option(int fd,int k) {
    unsigned v;
    socklen_t sl=sizeof v;
    CHECK(!getsockopt(fd,SOL_SOCKET,k,&v,&sl));
    return v;
}
struct sample {unsigned snd,queued,notsent,cwnd,unacked,window,charged;};
static struct sample read_state(int fd) {
    uint32_t mem[SK_MEMINFO_VARS]={0};
    socklen_t sl=sizeof mem;
    CHECK(!getsockopt(fd,SOL_SOCKET,SO_MEMINFO,mem,&sl) && sl>=4*(SK_MEMINFO_WMEM_QUEUED+1));
    union { struct tcp_info info; unsigned char data[512]; } u;
    sl=sizeof u;
    CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&u,&sl) && sl>=232);
    uint32_t wnd;
    memcpy(&wnd,u.data+228,4);
    return (struct sample){mem[SK_MEMINFO_SNDBUF],mem[SK_MEMINFO_WMEM_QUEUED],
        u.info.tcpi_notsent_bytes,u.info.tcpi_snd_cwnd,u.info.tcpi_unacked,wnd,mem[SK_MEMINFO_WMEM_ALLOC]};
}
static void dump(struct sample x){
    printf(" %u %u %u %u %u %u %u",x.snd,x.queued,x.notsent,x.cwnd,x.unacked,x.window,x.charged);
}
static void transfer(int side, int tx, unsigned port,unsigned size,unsigned count,
                     unsigned rate,unsigned writes,int load,unsigned idx){
    CHECK(!load && !rate && writes==1 && ((size==BLOCK && count==4)||(size==65536 && count==4)));
    unsigned arm=idx%9, profile=idx/9;
    unsigned start=arm==7?262144:arm==8?2097152:original[1];
    unsigned target=arm>=1 && arm<=6?(32768u<<arm):0;
    unsigned requested=target/2;
    unsigned mss=profile<2?1460:((profile-2)%3==0?1460:(profile-2)%3==1?1212:1372);
    unsigned lowat=(profile>=5 && profile<=7)?16384:0;
    if(tx) configure(start);
    int fd=socket(AF_INET,SOCK_STREAM,0);
    CHECK(fd>=0);
    if(tx && target) CHECK(!setsockopt(fd,SOL_SOCKET,SO_SNDBUF,&requested,sizeof requested));
    if(tx && lowat) CHECK(!setsockopt(fd,IPPROTO_TCP,TCP_NOTSENT_LOWAT,&lowat,sizeof lowat));
    if(tx && mss!=1460) CHECK(!setsockopt(fd,IPPROTO_TCP,TCP_MAXSEG,&mss,sizeof mss));
    unsigned clamp=49152;
    if(!tx && profile>=8) CHECK(!setsockopt(fd,IPPROTO_TCP,TCP_WINDOW_CLAMP,&clamp,sizeof clamp));
    unsigned prior=option(fd,SO_SNDBUF);
    if(!tx){
        struct sockaddr_in local=addr(side,port);
        CHECK(!bind(fd,(struct sockaddr *)&local,sizeof local) && !listen(fd,1));
        puts("LISTEN");
        int srv=fd;
        fd=accept(srv,NULL,NULL);
        CHECK(fd>=0);
        close(srv);
    }else{
        struct sockaddr_in a=addr(1-side,port);
        CHECK(!connect(fd,(struct sockaddr *)&a,sizeof a));
        unsigned actual;
        socklen_t sl=sizeof actual;
        CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_NOTSENT_LOWAT,&actual,&sl) && actual==lowat);
    }
    struct sample begin=read_state(fd),part={0},stop={0},resume={0};
    struct tcp_info info;
    socklen_t sl=sizeof info;
    CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&info,&sl));
    unsigned long before[5],ca[8],cb[8], probes=counter("TCPLossProbes");
    for(unsigned i=0;i<5;i++) before[i]=net(i);
    unsigned partial=0,polls=0,calls=0,peak=0,prior_bytes=0,firstbytes=0,under=0,over=0;
    uint64_t marks[4],first=0;
    clock_row(ca);
    uint64_t cpu=cpu_time(),t=ns();
    for(unsigned i=0;i<count;i++){
        memcpy(expected,&i,sizeof i);
        for(unsigned off=0;off<size;){
            ssize_t n;
            if(tx){
                unsigned h=off<136?136:off;
                struct iovec vec[2]={{expected+off,h-off},{expected+h,size-h}};
                struct msghdr msg={.msg_iov=vec+(off>=136),.msg_iovlen=off<136?2:1};
                n=sendmsg(fd,&msg,MSG_NOSIGNAL|MSG_DONTWAIT);
                int error=errno;
                struct sample x=read_state(fd);
                if(x.queued>peak) peak=x.queued;
                if(n<0){
                    CHECK(error==EAGAIN);
                    if(!polls){stop=x;prior_bytes=i*size+off;}
                    over+=x.queued>=x.snd;
                    struct pollfd p={.fd=fd,.events=POLLOUT};
                    CHECK(poll(&p,1,3000)==1 && (p.revents&POLLOUT));
                    x=read_state(fd);
                    under+=x.snd>=x.queued+(x.queued>>1);
                    if(!polls) resume=x;
                    polls++;
                    continue;
                }
                if(!calls) firstbytes=n;
                if((unsigned)n<size-off){
                    if(!partial) part=x;
                    partial++;
                }
            }else n=recv(fd,buf+off,size-off,0);
            CHECK(n>0);
            if(!calls) first=ns()-t;
            off+=n;
            calls++;
        }
        CHECK(tx || !memcmp(buf,expected,size));
        marks[i]=ns()-t;
        if(!tx && profile==1 && i<3) CHECK(!usleep(70000));
    }
    uint64_t end=ns();
    if(tx){
        int pending;
        do{
            CHECK(!ioctl(fd,TIOCOUTQ,&pending));
            if(pending) usleep(1000);
            CHECK(ns()-end<5000000000ULL);
        }while(pending);
    }
    uint64_t drain=ns()-t;
    cpu=cpu_time()-cpu;
    clock_row(cb);
    struct sample final=read_state(fd);
    union {struct tcp_info info; unsigned char data[512];} u;
    socklen_t len=sizeof u;
    CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&u,&len) && len>=228);
    unsigned ooo;
    memcpy(&ooo,u.data+224,4);
    printf("RESULT %u %u %u %llu %llu %llu %u %u %u %u %u %lu %u %u %u",
        port,info.tcpi_snd_mss,u.info.tcpi_snd_mss,(unsigned long long)(end-t),(unsigned long long)(end-t-marks[0]),0ULL,calls,u.info.tcpi_total_retrans,
        (unsigned)u.info.tcpi_bytes_retrans,u.info.tcpi_data_segs_out,u.info.tcpi_dsack_dups,
        counter("TCPLossProbes")-probes,ooo,u.info.tcpi_rtt,u.info.tcpi_rto);
    for(unsigned i=0;i<5;i++) printf(" %lu",net(i)-before[i]);
    for(unsigned j=0;j<8;j++) printf(" %lu",cb[j]-ca[j]);
    for(unsigned j=0;j<4;j++) printf(" %llu",(unsigned long long)marks[j]);
    printf(" %llu %llu %llu %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u",
        (unsigned long long)drain,(unsigned long long)cpu,(unsigned long long)first,
        partial,polls,peak,prior_bytes,firstbytes,under,over,prior,start,original[0],original[1],
        original[2],top,initial,lowat,target);
    dump(begin);dump(part);dump(stop);dump(resume);dump(final);
    puts("");
    close(fd);
    if(tx) configure(original[1]);
}
static void setup_budget(int side){
    if(side) return;
    FILE *f=fopen(path,"r");
    CHECK(f && fscanf(f,"%u%u%u",original,original+1,original+2)==3 && !fclose(f));
    f=fopen(maxpath,"r");
    CHECK(f && fscanf(f,"%u",&initial)==1 && !fclose(f));
    if(initial<MIB){
        f=fopen(maxpath,"w");
        CHECK(f && fprintf(f,"%u\n",MIB)>0 && !fclose(f));
    }
    top=original[2]<2*MIB?2*MIB:original[2];
}
