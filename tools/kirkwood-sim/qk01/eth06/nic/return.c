/* SPDX-License-Identifier: GPL-3.0-or-later */
/* ETH-06 F4. QEMU-only. Netlink helpers from the ARM926 VETH fixture. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <net/if.h>
#include <linux/rtnetlink.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

#define OK(x) do { if(!(x)) {fprintf(stderr,"NS_FAIL line=%d errno=%d\n",__LINE__,errno);exit(1);} } while(0)
#define L "eth0"
#define R "eth1"
#define A 0xc6120601U
#define B 0xc6120602U
static struct {struct nlmsghdr h; unsigned char body[1024];} req;
static void *add(unsigned n) {
    unsigned pos=NLMSG_ALIGN(req.h.nlmsg_len);
    OK(pos+n<=sizeof(req));
    req.h.nlmsg_len=pos+n;
    return (unsigned char *)&req+pos;
}
static struct rtattr *attr(int type,const void *data,unsigned n) {
    struct rtattr *a=add(RTA_LENGTH(n));
    a->rta_type=type;a->rta_len=RTA_LENGTH(n);
    if(n)memcpy(RTA_DATA(a),data,n);
    return a;
}
static void begin(unsigned type,int flags) {
    memset(&req,0,sizeof(req));
    req.h=(struct nlmsghdr){.nlmsg_type=type,.nlmsg_len=NLMSG_HDRLEN,.nlmsg_seq=1,
          .nlmsg_flags=NLM_F_REQUEST|NLM_F_ACK|flags};
}
static void apply(void) {
    int s=socket(AF_NETLINK,SOCK_RAW,NETLINK_ROUTE);
    struct sockaddr_nl kernel={.nl_family=AF_NETLINK};
    OK(s>=0 && sendto(s,&req,req.h.nlmsg_len,0,(void *)&kernel,sizeof(kernel))==(ssize_t)req.h.nlmsg_len);
    struct {struct nlmsghdr h;struct nlmsgerr ack;unsigned char extra[2048];} reply;
    OK(recv(s,&reply,sizeof(reply),0)>=(ssize_t)(sizeof(reply.h)+sizeof(reply.ack)));
    OK(reply.h.nlmsg_type==NLMSG_ERROR && reply.h.nlmsg_seq==1);
    if(reply.ack.error){errno=-reply.ack.error;OK(0);}
    close(s);
}
static void link_op(int type,const char *name,int ns,int up) {
    unsigned idx=if_nametoindex(name); OK(idx);
    begin(type,0);
    struct ifinfomsg *i=add(sizeof(*i)); i->ifi_index=idx;
    if(ns>=0)attr(IFLA_NET_NS_FD,&ns,sizeof(ns));
    if(up>=0){i->ifi_change=IFF_UP;i->ifi_flags=up?IFF_UP:0;}
    apply();
}
static void addr(int type,const char *name,unsigned ip) {
    unsigned idx=if_nametoindex(name); OK(idx);
    begin(type,type==RTM_NEWADDR?NLM_F_CREATE|NLM_F_EXCL:0);
    struct ifaddrmsg *a=add(sizeof(*a));
    a->ifa_family=AF_INET;a->ifa_prefixlen=30;a->ifa_index=idx;
    uint32_t v=htonl(ip);
    attr(IFA_LOCAL,&v,4);attr(IFA_ADDRESS,&v,4);apply();
}
static void identify(const char *name,unsigned char mac[6],int up) {
    int s=socket(AF_INET,SOCK_DGRAM,0);
    struct ifreq r={0};
    OK(strlen(name)<IFNAMSIZ);
    strcpy(r.ifr_name,name);
    OK(s>=0 && ioctl(s,SIOCGIFHWADDR,&r)==0);
    if(up<0)memcpy(mac,r.ifr_hwaddr.sa_data,6);
    else {
        OK(!memcmp(mac,r.ifr_hwaddr.sa_data,6));
        OK(ioctl(s,SIOCGIFFLAGS,&r)==0 && !!(r.ifr_flags&IFF_UP)==up);
    }
    close(s);
}
static int current(void) {
    int fd=open("/proc/self/ns/net",O_RDONLY|O_CLOEXEC);
    OK(fd>=0);return fd;
}
static ino_t inode(int fd) {
    struct stat s;OK(!fstat(fd,&s));return s.st_ino;
}
static void enter(int fd) {
    OK(!setns(fd,CLONE_NEWNET));
    int actual=current();OK(inode(actual)==inode(fd));close(actual);
}
static int make_ns(int root) {
    OK(!unshare(CLONE_NEWNET));
    int ns=current();enter(root);return ns;
}
static struct sockaddr_in ip4(unsigned ip,unsigned port) {
    return (struct sockaddr_in){.sin_family=AF_INET,.sin_port=htons(port),.sin_addr={htonl(ip)}};
}
static int bound(unsigned ip,unsigned port) {
    int s=socket(AF_INET,SOCK_STREAM,0);
    struct sockaddr_in a=ip4(ip,port);
    OK(s>=0 && !bind(s,(void *)&a,sizeof(a)));
    if(port)OK(!listen(s,1));
    return s;
}
static int connect_from(unsigned src,unsigned dst,int listener) {
    struct sockaddr_in a=ip4(dst,45168);
    int s=bound(src,0);
    int rc=connect(s,(void *)&a,sizeof(a));
    if(listener<0){OK(rc<0 && errno==ECONNREFUSED);close(s);return -1;}
    OK(!rc);return s;
}
static int take(int s,unsigned peer) {
    struct sockaddr_in a={0};socklen_t n=sizeof(a);
    int fd=accept(s,(void *)&a,&n);OK(fd>=0 && ntohl(a.sin_addr.s_addr)==peer);
    return fd;
}
static void exchange(int c,int s,int salt) {
    unsigned char tx[4096],rx[4096];
    for(unsigned i=0;i<sizeof(tx);i++)tx[i]=(i+salt)&255;
    OK(send(c,tx,sizeof(tx),MSG_NOSIGNAL)==sizeof(tx));
    OK(recv(s,rx,sizeof(rx),MSG_WAITALL)==sizeof(rx) && !memcmp(tx,rx,sizeof(tx)));
    OK(send(s,rx,sizeof(rx),MSG_NOSIGNAL)==sizeof(rx));
    OK(recv(c,rx,sizeof(rx),MSG_WAITALL)==sizeof(rx) && !memcmp(tx,rx,sizeof(tx)));
}
#include <poll.h>
#define GROUP 0xefff0601U
#define CONTROL 0xc6120a01U
#define PORT 45169

/* Use a second UDP sink in the initial namespace. A positive control
 * checks that its receive queue is actually observable. */
static int udp_sink(unsigned ip) {
    int fd=socket(AF_INET,SOCK_DGRAM,0);
    struct sockaddr_in any=ip4(INADDR_ANY,PORT);
    OK(fd>=0 && !bind(fd,(void *)&any,sizeof(any)));
    struct ip_mreq membership={{htonl(GROUP)},{htonl(ip)}};
    OK(!setsockopt(fd,IPPROTO_IP,IP_ADD_MEMBERSHIP,&membership,sizeof(membership)));
    return fd;
}
static void datagram(unsigned from,unsigned to,unsigned char tag,int target,int excluded) {
    struct sockaddr_in src=ip4(from,0),dst=ip4(to,PORT);
    int fd=socket(AF_INET,SOCK_DGRAM,0),yes=1;
    OK(fd>=0 && !bind(fd,(void *)&src,sizeof(src)));
    OK(!setsockopt(fd,SOL_SOCKET,SO_BROADCAST,&yes,sizeof(yes)));
    OK(!setsockopt(fd,IPPROTO_IP,IP_MULTICAST_IF,&src.sin_addr,sizeof(src.sin_addr)));
    OK(sendto(fd,&tag,1,0,(void *)&dst,sizeof(dst))==1);
    struct pollfd sinks[]={{target,POLLIN,0},{excluded,POLLIN,0}};
    OK(poll(sinks,2,1000)==1 && sinks[0].revents==POLLIN);
    unsigned char received=0;
    struct sockaddr_in sender={0};
    socklen_t len=sizeof(sender);
    OK(recvfrom(target,&received,1,0,(void *)&sender,&len)==1);
    OK(received==tag && ntohl(sender.sin_addr.s_addr)==from);
    OK(poll(sinks,2,100)==0);
    close(fd);
}

static void test_udp(int root,int left,int right) {
    enter(root);
    addr(RTM_NEWADDR,"lo",CONTROL);
    int mgmt=udp_sink(CONTROL);
    enter(right);
    int service=udp_sink(B);
    enter(root);
    datagram(CONTROL,CONTROL,1,mgmt,service);
    enter(left);
    datagram(A,B,2,service,mgmt);
    datagram(A,INADDR_BROADCAST,3,service,mgmt);
    datagram(A,GROUP,4,service,mgmt);
    puts("NS_UNICAST_BROADCAST_MULTICAST_SEPARATE");
    /* Make the same address local in both domains. Prove delivery to
     * the lab sink only when the packet crosses the PCI link. */
    enter(right);
    addr(RTM_NEWADDR,R,CONTROL);
    enter(left);
    begin(RTM_NEWROUTE,NLM_F_CREATE|NLM_F_EXCL);
    struct rtmsg *route=add(sizeof(*route));
    route->rtm_family=AF_INET;
    route->rtm_dst_len=32;
    route->rtm_table=RT_TABLE_MAIN;
    route->rtm_protocol=RTPROT_STATIC;
    route->rtm_scope=RT_SCOPE_LINK;
    route->rtm_type=RTN_UNICAST;
    unsigned idx=if_nametoindex(L),target=htonl(CONTROL);
    attr(RTA_DST,&target,sizeof(target));attr(RTA_OIF,&idx,sizeof(idx));apply();
    datagram(A,CONTROL,5,service,mgmt);
    enter(root);
    datagram(CONTROL,CONTROL,6,mgmt,service);
    puts("NS_DUPLICATE_LOCAL_ADDRESS_SEPARATE");
    close(mgmt);close(service);
    enter(right);
    addr(RTM_DELADDR,R,CONTROL);
}
/* QEMU VersatilePB only. Two rtl8139 NICs sharing a private hub. */
static void no_address(const char *name) {
    int s=socket(AF_INET,SOCK_DGRAM,0);
    struct ifreq r={0};
    strcpy(r.ifr_name,name);
    OK(s>=0 && ioctl(s,SIOCGIFADDR,&r)<0 && errno==EADDRNOTAVAIL);
    close(s);
}
static void returned(const char *name,unsigned char mac[6]) {
    for(int k=0;k<200 && !if_nametoindex(name);k++)usleep(10000);
    OK(if_nametoindex(name));
    identify(name,mac,0);
    no_address(name);
}
int main(void) {
    setbuf(stdout,NULL);
    OK(getppid()==1 && getuid()==0 && if_nametoindex("lo")==1);
    alarm(25);
    unsigned char l[6]={0x52,0x54,0x00,0x12,0x34,0x01};
    unsigned char r[6]={0x52,0x54,0x00,0x12,0x34,0x02};
    identify(L,l,0);identify(R,r,0);no_address(L);no_address(R);
    puts("NS_PCI_DOWN_ON_BOOT");
    int root=current(),left=make_ns(root),right=make_ns(root);
    OK(inode(root)!=inode(left) && inode(root)!=inode(right) && inode(left)!=inode(right));
    link_op(RTM_NEWLINK,"lo",-1,1);
    int ctrl=bound(0,45168),client=connect_from(INADDR_LOOPBACK,INADDR_LOOPBACK,ctrl);
    int server=take(ctrl,INADDR_LOOPBACK);
    exchange(client,server,1);
    link_op(RTM_NEWLINK,L,left,-1);link_op(RTM_NEWLINK,R,right,-1);
    OK(!if_nametoindex(L) && !if_nametoindex(R));puts("NS_MOVE_OK");
    enter(left);OK(!if_nametoindex(R));link_op(RTM_NEWLINK,L,-1,1);
    addr(RTM_NEWADDR,L,A);identify(L,l,1);
    enter(right);OK(!if_nametoindex(L));link_op(RTM_NEWLINK,R,-1,1);
    addr(RTM_NEWADDR,R,B);identify(R,r,1);
    enter(left);connect_from(A,B,-1);puts("NS_WILDCARD_SEPARATE_OK");
    enter(right);int listener=bound(B,45168);
    enter(left);int c=connect_from(A,B,listener);
    enter(right);int s=take(listener,A);
    exchange(c,s,2);exchange(client,server,3);puts("NS_TCP_4096_OK");
    test_udp(root,left,right);
    puts("NS_READY_WITH_LIVE_SOCKETS");
    OK(getchar()==10);
    close(c);close(s);
    enter(root);close(right);
    OK(!if_nametoindex(R));
    enter(left);c=connect_from(A,B,listener);s=take(listener,A);
    exchange(c,s,4);close(c);close(s);puts("NS_SOCKET_RETAINS_DOMAIN");
    close(listener);enter(root);
    returned(R,r);puts("NS_LOST_LAST_REF_PCI_DOWN_NO_ADDRESS");
    exchange(client,server,5);
    enter(left);addr(RTM_DELADDR,L,A);link_op(RTM_NEWLINK,L,-1,0);identify(L,l,0);
    link_op(RTM_NEWLINK,L,root,-1);OK(!if_nametoindex(L));
    enter(root);close(left);returned(L,l);puts("NS_EXPLICIT_PCI_RETURN_DOWN_NO_ADDRESS");
    exchange(client,server,6);
    close(server);close(client);close(ctrl);close(root);
    puts("NS_MANAGEMENT_OK");return 0;
}
