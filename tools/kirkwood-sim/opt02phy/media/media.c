/* SPDX-License-Identifier: GPL-2.0-only */
/* Isolated ARM lab harness. Unmodified ReadyMedia 1.3.3 send_file and Linux
 * sys_sendfile with bounded numeric observations. No discovery, DB or TLS. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>
#define HAVE_LINUX_SENDFILE_API 1
#define HAVE_SENDFILE 1
#include "sendfile.h"
#define MAX_BUFFER_SIZE 2147483647
#define MIN_BUFFER_SIZE 65536
#define DPRINTF(...) ((void)0)
struct upnphttp { struct { int fd; } ev; };
static unsigned seq, calls, falls;
static off_t done, begin;
static int last_error;
static int traced_sf(int sock,int file,off_t *pos,off_t len) {
    off_t before=*pos;
    int n=sys_sendfile(sock,file,pos,len);
    int save=errno;
    ++calls;
    if(n>0) done+=n;
    last_error=n<0?save:0;
    if(calls<=8)
        dprintf(1,"MEDIA SF id=%u offset=%lld ask=%lld ret=%d errno=%d next=%lld\n",
            seq,(long long)before,(long long)len,n,last_error,(long long)*pos);
    errno=save;
    return n;
}
static ssize_t traced_write(int fd,const void *buf,size_t len) {
    ssize_t n=write(fd,buf,len);
    int save=errno;
    ++falls;
    last_error=n<0?save:0;
    if(falls<=4)
        dprintf(1,"MEDIA FALL id=%u offset=%lld ask=%zu ret=%zd errno=%d\n",
            seq,(long long)(begin+done),len,n,last_error);
    if(n>0) done+=n;
    errno=save;
    return n;
}
#define sys_sendfile traced_sf
#define write traced_write
#include "send_file.inc"
#undef write
#undef sys_sendfile

static int decimal(const char **p,off_t *v) {
    unsigned long long n=0;
    const char *s=*p;
    while (*s>='0' && *s<='9') {
        unsigned d=*s-'0';
        if(n>((unsigned long long)INT64_MAX-d)/10) return 0;
        n=n*10+d;
        ++s;
    }
    if(s==*p) return 0;
    *v=(off_t)n;
    *p=s;
    return 1;
}
static int interval(const char *s,off_t size,off_t *first,off_t *last) {
    if(strncasecmp(s,"bytes=",6)) return 0;
    s+=6;
    if(*s=='-') {
        ++s;
        off_t suffix;
        if(!decimal(&s,&suffix) || !suffix) return 0;
        *first=suffix>=size?0:size-suffix;
    } else {
        if(!decimal(&s,first) || *first>=size || *s!='-') return 0;
        ++s;
        if(*s && !decimal(&s,last)) return 0;
        if(*last>=size) *last=size-1;
    }
    return !*s && *first<=*last;
}
static void reject(int c,int code,off_t size) {
    dprintf(c,"HTTP/1.1 %d Rejected\r\nConnection: close\r\nContent-Length: 0\r\n",code);
    if(code==416) dprintf(c,"Content-Range: bytes */%lld\r\n",(long long)size);
    dprintf(c,"\r\n");
    dprintf(1,"MEDIA REJECT id=%u status=%d\n",seq,code);
}
static void request(int c) {
    char raw[8192],head[512],content[128]="";
    size_t used=0;
    alarm(10);
    for(;;) {
        ssize_t n=read(c,raw+used,sizeof(raw)-1-used);
        if(n<=0 || memchr(raw+used,0,n)) return;
        used+=n;raw[used]=0;
        if(strstr(raw,"\r\n\r\n")) break;
        if(used==sizeof(raw)-1) return;
    }
    alarm(0);
    char *s=strstr(raw,"\r\n");
    *s=0;
    if(strcmp(raw,"GET /big HTTP/1.1") && strcmp(raw,"GET /big HTTP/1.0"))
        return reject(c,404,0);
    int fd=open("/tmp/data/big",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    struct stat st;
    if(fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size<=0)
        return reject(c,500,0);
    off_t last=st.st_size-1;
    int range=0;
    for(s+=2;*s!='\r';) {
        char *end=strstr(s,"\r\n");
        if(!end) return reject(c,400,0);
        *end=0;
        if(!strncasecmp(s,"range:",6)) {
            s+=6;
            while(*s==' ' || *s=='\t') ++s;
            if(range || !interval(s,st.st_size,&begin,&last)) return reject(c,416,st.st_size);
            range=1;
        }
        s=end+2;
    }
    if(range) snprintf(content,sizeof(content),"Content-Range: bytes %lld-%lld/%lld\r\n",
        (long long)begin,(long long)last,(long long)st.st_size);
    off_t size=last-begin+1;
    int hlen=snprintf(head,sizeof(head),
        "HTTP/1.1 %s\r\nConnection: close\r\nContent-Type: application/octet-stream\r\n"
        "Accept-Ranges: bytes\r\n%sContent-Length: %lld\r\n\r\n",
        range?"206 Partial Content":"200 OK",content,(long long)size);
    dprintf(1,"MEDIA GET id=%u status=%d offset=%lld size=%lld\n",seq,
        range?206:200,(long long)begin,(long long)size);
    if(hlen<=0 || (size_t)hlen>=sizeof(head) || send(c,head,hlen,MSG_MORE)!=hlen) return;
    struct upnphttp h={{c}};
    send_file(&h,fd,begin,last);
    close(fd);
    dprintf(1,"MEDIA DONE id=%u sent=%lld calls=%u fallback=%u errno=%d complete=%d\n",
        seq,(long long)done,calls,falls,last_error,done==size);
}
int main(int argc,char **argv) {
    (void)argv;
    if(argc!=1) return 2;
    int l=socket(AF_INET,SOCK_STREAM,0),one=1;
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons(8099),.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    if(l<0 || setsockopt(l,SOL_SOCKET,SO_REUSEADDR,&one,sizeof(one))
      || bind(l,(void*)&addr,sizeof(addr)) || listen(l,8)
      || signal(SIGPIPE,SIG_IGN)==SIG_ERR || signal(SIGCHLD,SIG_IGN)==SIG_ERR) return 1;
    dprintf(1,"MEDIA READY\n");
    pid_t pid=getpid();
    for(;;){
        int c=accept(l,NULL,NULL);
        if(c<0){if(errno==EINTR) continue;return 1;}
        ++seq;
        pid_t p=fork();
        if(p<0) reject(c,503,0);
        if(!p){
            close(l);
            if(prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid()!=pid) _exit(1);
            request(c);close(c);_exit(0);
        }
        close(c);
    }
}
