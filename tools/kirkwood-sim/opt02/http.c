#define main nfs_probe_main
#include "probe.c"
#undef main
#include <sys/socket.h>
#include <arpa/inet.h>

int main(int argc, char **argv) {
    if(argc!=2 || access("/mnt/guest.sh",R_OK)) return 2;
    int fd=open("/mnt/payload",O_RDONLY);
    if(fd<0) fail("reference");
    load(fd,ref,DOSE);
    close(fd);
    memset(buf,0x55,sizeof(buf));
    int slow=!strcmp(argv[1],"slow"), aborting=!strcmp(argv[1],"early");
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons(8099),.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    fd=socket(AF_INET,SOCK_STREAM,0);
    if(fd<0) fail("socket");
    if(slow || aborting) {
        int n=32768;
        if(setsockopt(fd,SOL_SOCKET,SO_RCVBUF,&n,sizeof(n))) fail("rcvbuf");
    }
    if(connect(fd,(struct sockaddr *)&addr,sizeof(addr))) fail("connect");
    char hdr[2048]={0};
    static const char request[]="GET /payload HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n";
    char a[256],b[256],m[256],n[256];
    snap("/sys/block/md0/stat","",m,sizeof(m));
    snap("/proc/stat","cpu ",a,sizeof(a));
    unsigned long long t=ns(CLOCK_MONOTONIC),t0=t;
    if(write(fd,request,sizeof(request)-1)!=(ssize_t)sizeof(request)-1) fail("GET");
    unsigned i=0;
    for(;i<sizeof(hdr)-1;i++){
        load(fd,(unsigned char*)hdr+i,1);
        if(i>=3 && !memcmp(hdr+i-3,"\r\n\r\n",4)) break;
    }
    if(!strstr(hdr," 200 ") || !strstr(hdr,"8388608")) {fprintf(stderr,"%s",hdr);fail("header");}
    unsigned blocks=aborting ? 1 : DOSE/STEP;
    for(unsigned j=0;j<blocks;j++) {
        if(slow && j%8==4) usleep(10000);
        load(fd,buf+j*STEP,STEP);
        unsigned long long next=ns(CLOCK_MONOTONIC);
        dt[j]=next-t;
        t=next;
    }
    snap("/proc/stat","cpu ",b,sizeof(b));
    if(!aborting && read(fd,hdr,1)!=0) fail("EOF");
    close(fd);
    if(aborting) usleep(100000);
    snap("/sys/block/md0/stat","",n,sizeof(n));
    if(memcmp(ref,buf,blocks*STEP)) fail("payload");
    printf("HTTP %s %u %u %llu\nCPU %sCPU %sMD %sMD %sGAPS",argv[1],blocks*STEP,i+1,t-t0,a,b,m,n);
    for(unsigned j=0;j<blocks;j++) printf(" %llu",dt[j]);
    puts("\nEND-HTTP");
    return 0;
}
