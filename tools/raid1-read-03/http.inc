/* Range version of OPT-02/c/v3/http.c. Only the guest loopback is reachable. */
#include <sys/socket.h>
#include <arpa/inet.h>
static void receive(int sock,void *ptr,unsigned length)
{
    while(length){
        ssize_t got=read(sock,ptr,length);
        OK(got>0);
        length-=got;
        ptr=(char*)ptr+got;
    }
}
static void http(int mode)
{
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons(8099),
                             .sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    int s=socket(AF_INET,SOCK_STREAM,0);
    OK(s>=0 && !connect(s,(struct sockaddr *)&addr,sizeof(addr)));
    char hdr[2048]={0};
    static const char request[]="GET /big HTTP/1.1\r\nHost: localhost\r\n"
        "Range: bytes=1073741824-1350565887\r\nConnection: close\r\n\r\n";
    unsigned long long begin=us(),prev=begin;
    OK(write(s,request,sizeof(request)-1)==sizeof(request)-1);
    for(unsigned i=0;i<sizeof(hdr)-1;i++){
        receive(s,hdr+i,1);
        if(i>=3 && !memcmp(hdr+i-3,"\r\n\r\n",4)) break;
    }
    OK(strstr(hdr," 206 ") && strstr(hdr,"1073741824-1350565887/5368709120"));
    unsigned n=0,first=0;
    for(unsigned p=0;p<264*M;p+=sizeof(buf)){
        receive(s,buf,sizeof(buf));
        fill(BEGIN+p);
        OK(!memcmp(ref,buf,sizeof(buf)));
        unsigned long long now=us();
        times[n++]=now-prev;
        prev=now;
        unsigned r=p+sizeof(buf);
        if(r==M) first=now-begin;
        if(!(r%(16*M)) || r==117*M || r==264*M) state(mode,r/1024);
    }
    OK(!read(s,buf,1) && !close(s));
    qsort(times,n,sizeof(*times),compare);
    printf("TIME_US %u %llu %u %u %u %u %u\n", n,prev-begin,first,times[(n-1)/2],
           times[(n*95-1)/100],times[(n*99-1)/100],times[n-1]);
}
