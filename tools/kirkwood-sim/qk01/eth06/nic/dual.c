/* SPDX-License-Identifier: GPL-3.0-or-later
 * Guest only. Two pairs of PCI NICs on independent private hubs.
 * Reuse the tested namespace, address and management controls.
 */
#define main recovery_main
#include "return.c"
#undef main
#include <time.h>
#include <sys/wait.h>

enum { BLOCK=16384, BLOCKS=32 };
struct sample { unsigned lane; unsigned long long first,last,gap; };
static unsigned long long stamp(void)
{
    struct timespec ts;
    OK(!clock_gettime(CLOCK_MONOTONIC,&ts));
    return ts.tv_sec*1000000000ULL+ts.tv_nsec;
}
static void send_run(int fd,int lane,int trial,int rate,int notify,int start)
{
    unsigned char data[BLOCK];
    char mark=0;
    if(start>=0) OK(read(start,&mark,1)==1);
    unsigned long long t=stamp();
    for(unsigned b=0;b<BLOCKS;b++) {
        if(rate && b) {
            unsigned long long deadline=t+(1000000000ULL*BLOCK*b)/(rate*1048576ULL);
            struct timespec when={deadline/1000000000ULL,deadline%1000000000ULL};
            OK(!clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&when,NULL));
        }
        memset(data,trial*3+lane+b,sizeof(data));
        size_t pos=0;
        while(pos<sizeof(data)) {
            ssize_t n=send(fd,data+pos,sizeof(data)-pos,MSG_NOSIGNAL);
            OK(n>0); pos+=n;
        }
        if(!b && notify>=0) OK(write(notify,&mark,1)==1);
    }
    OK(!shutdown(fd,SHUT_WR));
}
static void receive_run(int fd,int lane,int trial,int pipefd)
{
    struct sample r={.lane=lane};
    unsigned char data[BLOCK], expected[BLOCK];
    for(unsigned b=0;b<BLOCKS;b++) {
        OK(recv(fd,data,sizeof(data),MSG_WAITALL)==sizeof(data));
        unsigned long long at=stamp();
        if(!b)r.first=at;
        else if(at-r.last>r.gap)r.gap=at-r.last;
        r.last=at;
        memset(expected,trial*3+lane+b,sizeof(expected));
        OK(!memcmp(expected,data,sizeof(data)));
    }
    OK(recv(fd,data,1,0)==0);
    OK(write(pipefd,&r,sizeof(r))==sizeof(r));
}
static void one(int ns[4],int root,int id,int lanes,int bits,int rate,int first)
{
    int tx[2],rx[2],data[2],signalpipe[2];
    OK(!pipe(data) && !pipe(signalpipe));
    for(int k=0;k<lanes;k++) {
        unsigned ip=A+4*k,peer=ip+1;
        enter(ns[2*k]); int s=bound(ip,45168+id);
        enter(ns[2*k+1]); int c=bound(peer,0);
        struct sockaddr_in dst=ip4(ip,45168+id);
        OK(!connect(c,(void *)&dst,sizeof(dst)));
        enter(ns[2*k]); int a=take(s,peer);close(s);
        tx[k]=bits&(1<<k)?c:a;
        rx[k]=bits&(1<<k)?a:c;
    }
    enter(root);
    for(int k=0;k<lanes;k++) {
        pid_t pid=fork();OK(pid>=0);
        if(!pid){receive_run(rx[k],k,id,data[1]);_exit(0);}
    }
    for(int k=0;k<lanes;k++) {
        pid_t pid=fork();OK(pid>=0);
        if(!pid){
            send_run(tx[k],k,id,rate,lanes==2 && k==first?signalpipe[1]:-1,
                     k==first?-1:signalpipe[0]);
            _exit(0);
        }
    }
    close(data[1]);close(signalpipe[0]);close(signalpipe[1]);
    for(int k=0;k<lanes;k++){close(tx[k]);close(rx[k]);}
    for(int k=0;k<2*lanes;k++){
        int status;
        OK(wait(&status)>0 && WIFEXITED(status) && WEXITSTATUS(status)==0);
    }
    for(int k=0;k<lanes;k++){
        struct sample r;
        OK(read(data[0],&r,sizeof(r))==sizeof(r));
        printf("FLOW %d %d %d %d %d %u %llu %llu %llu\n",id,lanes,bits,rate,first,
               r.lane,r.first,r.last,r.gap);
    }
    close(data[0]);
}
int main(void)
{
    setbuf(stdout,NULL);
    OK(getppid()==1 && getuid()==0 && if_nametoindex("lo")==1);
    alarm(80);
    int root=current(),ns[4],id=0;
    unsigned char mac[4][6];
    char name[]="eth0";
    link_op(RTM_NEWLINK,"lo",-1,1);
    int control=bound(0,45168),c=connect_from(INADDR_LOOPBACK,INADDR_LOOPBACK,control);
    int s=take(control,INADDR_LOOPBACK);
    for(int i=0;i<4;i++){
        name[3]='0'+i;
        identify(name,mac[i],-1);OK(mac[i][5]==1+i);no_address(name);
        ns[i]=make_ns(root);
        link_op(RTM_NEWLINK,name,ns[i],-1);
        enter(ns[i]);link_op(RTM_NEWLINK,name,-1,1);
        addr(RTM_NEWADDR,name,A+4*(i/2)+i%2);identify(name,mac[i],1);
        enter(root);OK(!if_nametoindex(name));
    }
    for(int k=0;k<2;k++){
        enter(ns[2*k+1]);connect_from(A+4*k+1,A+4*k,-1);enter(root);
    }
    puts("DUAL_ISOLATED");
    for(int rate=0;rate<=4;rate+=2) {
        for(int dir=0;dir<2;dir++) one(ns,root,++id,1,dir,rate,0);
        for(int dir=0;dir<4;dir++)for(int first=0;first<2;first++){
            one(ns,root,++id,2,dir,rate,first);exchange(c,s,id);
        }
    }
    for(int i=0;i<4;i++){
        name[3]='0'+i;
        enter(ns[i]);addr(RTM_DELADDR,name,A+4*(i/2)+i%2);
        link_op(RTM_NEWLINK,name,-1,0);link_op(RTM_NEWLINK,name,root,-1);
        enter(root);close(ns[i]);returned(name,mac[i]);
    }
    exchange(c,s,id+1);puts("DUAL_RETURNED");
    return 0;
}
