#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <linux/rtnetlink.h>
#include <net/if.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#define OK(e) do { if(!(e)){perror(#e);exit(1);} } while(0)
struct request { struct nlmsghdr h; union { struct ifinfomsg link; struct rtmsg rt; } u; char data[256]; };
static struct rtattr *add(struct request *r,int type,unsigned value)
{
    struct rtattr *a=(void*)((char*)r+NLMSG_ALIGN(r->h.nlmsg_len));
    a->rta_type=type;
    a->rta_len=RTA_LENGTH(sizeof(value));
    memcpy(RTA_DATA(a),&value,sizeof(value));
    r->h.nlmsg_len=NLMSG_ALIGN(r->h.nlmsg_len)+RTA_ALIGN(a->rta_len);
    return a;
}
static void send_request(struct request *r)
{
    int fd=socket(AF_NETLINK,SOCK_RAW,NETLINK_ROUTE);
    OK(fd>=0);
    r->h.nlmsg_flags|=NLM_F_REQUEST|NLM_F_ACK;
    r->h.nlmsg_seq=1;
    struct sockaddr_nl dest={.nl_family=AF_NETLINK};
    OK(sendto(fd,r,r->h.nlmsg_len,0,(void*)&dest,sizeof dest)>0);
    OK(recv(fd,r,sizeof(*r),0)>=(int)NLMSG_LENGTH(sizeof(struct nlmsgerr)) && r->h.nlmsg_type==NLMSG_ERROR);
    errno=-((struct nlmsgerr*)NLMSG_DATA(&r->h))->error;
    OK(!errno);
    close(fd);
}
int main(int argc,char **argv)
{
    struct request r={0};
    OK(argc>=2);
    if(!strcmp(argv[1],"new")){
        int p[2]; OK(!pipe(p));
        int id=fork(); OK(id>=0);
        char c=0;
        if(!id){
            close(p[0]); close(1);
            OK(!unshare(CLONE_NEWNET));
            OK(write(p[1],"x",1)==1);
            for(;;) pause();
        }
        close(p[1]); OK(read(p[0],&c,1)==1);
        r.h.nlmsg_type=RTM_NEWLINK;
        r.h.nlmsg_len=NLMSG_LENGTH(sizeof(r.u.link));
        r.u.link.ifi_index=if_nametoindex("eth1"); OK(r.u.link.ifi_index);
        add(&r,IFLA_NET_NS_PID,id);
        send_request(&r);
        printf("%d\n",id);
    }else if(!strcmp(argv[1],"route")){
        OK(argc==4);
        int create=atoi(argv[3]);
        r.h.nlmsg_type=create?RTM_NEWROUTE:RTM_DELROUTE;
        r.h.nlmsg_flags=create?NLM_F_CREATE|NLM_F_EXCL:0;
        r.h.nlmsg_len=NLMSG_LENGTH(sizeof(r.u.rt));
        r.u.rt=(struct rtmsg){.rtm_family=AF_INET,.rtm_dst_len=32,.rtm_table=RT_TABLE_MAIN,
          .rtm_protocol=RTPROT_STATIC,.rtm_scope=RT_SCOPE_LINK,.rtm_type=RTN_UNICAST};
        add(&r,RTA_DST,inet_addr("198.18.0.2"));
        add(&r,RTA_OIF,if_nametoindex("eth0"));
        if(create){
            struct rtattr *a=add(&r,RTA_METRICS,0);
            r.h.nlmsg_len-=4;
            add(&r,*argv[2]=='I'?RTAX_INITRWND:*argv[2]=='T'?RTAX_INITCWND:RTAX_WINDOW,create);
            a->rta_len=RTA_LENGTH(RTA_LENGTH(4));
        }
        send_request(&r);
    }else{
        OK(argc>=3);
        char path[80]; snprintf(path,sizeof path,"/proc/%d/ns/net",atoi(argv[1]));
        FILE *ns=fopen(path,"re");OK(ns); OK(!setns(fileno(ns),CLONE_NEWNET));
        execvp(argv[2],argv+2);
        OK(0);
    }
}
