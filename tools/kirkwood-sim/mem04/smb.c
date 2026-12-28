/* SPDX-License-Identifier: GPL-3.0-or-later */
/* In the disposable ARM guest only. Record sizes for the synthetic SMB socket. */
#define _GNU_SOURCE
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <sys/types.h>
#include <netinet/in.h>
#include <linux/sock_diag.h>
#include <linux/sockios.h>
#include <errno.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#include <time.h>

static unsigned long long stamp(clockid_t id)
{
    struct timespec t;
    if(clock_gettime(id,&t)) return 0;
    return t.tv_sec*1000000000ULL+t.tv_nsec;
}

ssize_t sendmsg(int fd, const struct msghdr *msg, int flags)
{
    static ssize_t (*real_send)(int,const struct msghdr *,int);
    if(!real_send) real_send=dlsym(RTLD_NEXT,"sendmsg");
    if(!real_send) _exit(121);
    unsigned long long start=stamp(CLOCK_MONOTONIC);
    ssize_t n=real_send(fd,msg,flags);
    int err=errno;
    unsigned long long stop=stamp(CLOCK_MONOTONIC);
    struct sockaddr_in sa;
    socklen_t sl=sizeof sa;
    if(!getsockname(fd,(void *)&sa,&sl) && sa.sin_family==AF_INET && sa.sin_port==htons(445)) {
        int snd=-1, out=-1, nsd=-1;
        unsigned offer=0,mem[SK_MEMINFO_VARS]={0};
        for(unsigned j=0;j<msg->msg_iovlen;j++) offer+=msg->msg_iov[j].iov_len;
        sl=sizeof snd;
        if(getsockopt(fd,SOL_SOCKET,SO_SNDBUF,&snd,&sl)) snd=-1;
        sl=sizeof mem;
        int valid=!getsockopt(fd,SOL_SOCKET,SO_MEMINFO,mem,&sl) && sl>=4*(SK_MEMINFO_WMEM_QUEUED+1);
        if(ioctl(fd,TIOCOUTQ,&out)) out=-1;
        if(ioctl(fd,SIOCOUTQNSD,&nsd)) nsd=-1;
        char line[256];
        int len=snprintf(line,sizeof line,"M %llu %llu %llu %u %zd %d %d %d %d %d %u %d\n",
            start,stop,stamp(CLOCK_PROCESS_CPUTIME_ID),offer,n,n<0?err:0,snd,
            valid?(int)mem[SK_MEMINFO_WMEM_QUEUED]:-1,out,nsd,(unsigned)msg->msg_iovlen,
            !!((fcntl(fd,F_GETFL)&O_NONBLOCK)||(flags&MSG_DONTWAIT)));
        int log=open("/run/qk.smblog",O_WRONLY|O_APPEND|O_CLOEXEC|O_NOFOLLOW);
        if(log>=0) {
            if(len>0 && len<(int)sizeof line) (void)write(log,line,len);
            close(log);
        }
    }
    errno=err;
    return n;
}
