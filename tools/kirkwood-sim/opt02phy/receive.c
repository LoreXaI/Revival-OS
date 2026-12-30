/* Only for the disposable, loopback-only OPT-02 guest. */
#define main original_probe
#include "probe.c"
#undef main
#include <sys/socket.h>
#include <arpa/inet.h>

#ifdef FAST
#include "equal.h"
#else
#define different memcmp
#endif

#define TOTAL (33*DOSE)
static unsigned long long gaps[264];

static void stamp(unsigned j) {
    for(unsigned i=0;i<DOSE;i+=M) memcpy(ref+i,&j,sizeof(j));
}
static int makefile(void) {
    int fd=open("/tmp/data/big",O_WRONLY|O_EXCL|O_CREAT,0644);
    if(fd<0) fail("create");
    for(unsigned i=0;i<33;i++) {
        stamp(i);
        size_t used=0;
        while(used<DOSE) {
            ssize_t r=write(fd,ref+used,DOSE-used);
            if(r<=0) fail("write");
            used+=r;
        }
    }
    if(fsync(fd) || close(fd)) fail("fixture");
    return 0;
}
static void verify(unsigned pos, unsigned len) {
    unsigned used=0;
    while(len) {
        stamp(pos/DOSE);
        unsigned n=DOSE-pos%DOSE;
        if(n>len) n=len;
        if(different(ref+pos%DOSE,buf+used,n)) fail("mismatch");
        used+=n; pos+=n; len-=n;
    }
}
static void edge(struct edge *e) {
    snap("/sys/block/md0/stat","",e->ao,sizeof(e->ao));
    snap("/sys/block/sdb/stat","",e->member[0],256);
    snap("/sys/block/sdc/stat","",e->member[1],256);
    snap("/proc/meminfo","MemAvailable:",e->mr,512);
    snap("/proc/stat","cpu ",e->cpu,sizeof(e->cpu));
}
static void report(const struct edge *e) {
    printf("CPU %sMD %sB %sC %sMEM %s",e->cpu,e->ao,e->member[0],e->member[1],e->mr);
}

int main(int argc, char **argv) {
    if(argc!=2 || access("/mnt/guest.sh",R_OK)) return 2;
#ifdef FAST
    if(!strcmp(argv[1],"make")) selftest();
#endif
    int fd=open("/mnt/payload",O_RDONLY);
    if(fd<0) fail("reference");
    load(fd,ref,DOSE);
    close(fd);
    if(!strcmp(argv[1],"make")) return makefile();
    memset(buf,0x55,sizeof(buf));
    unsigned pos=0, len=TOTAL, block=M;
    int partial=1, paced=0, early=0;
    if(!strcmp(argv[1],"stream")) partial=0;
    else if(!strcmp(argv[1],"abort")) {partial=0; early=1; len=65536;}
    else if(!strcmp(argv[1],"tail")) {len=3843;pos=TOTAL-len;}
    else if(!strcmp(argv[1],"cold") || !strcmp(argv[1],"hot")) {pos=63*M+3843;len=DOSE+253;}
    else if(!strcmp(argv[1],"paced")) {pos=70*M+253;len=DOSE;block=65536;paced=1;}
    else if(!strcmp(argv[1],"one")) {pos=96*M;len=32*M;}
    else if(!strcmp(argv[1],"two")) {pos=112*M+253;len=32*M;block=131072;}
    else return 2;
    char range[80]={0},request[256],hdr[4096]={0};
    if(partial) snprintf(range,sizeof(range),"Range: bytes=%u-%u\r\n",pos,pos+len-1);
    int h=snprintf(request,sizeof(request),"GET /big HTTP/1.1\r\nHost: localhost\r\n%sConnection: close\r\n\r\n",range);
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons(8099),.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    fd=socket(AF_INET,SOCK_STREAM,0);
    if(fd<0) fail("socket");
    if(paced || early) {
        int n=32768;
        if(setsockopt(fd,SOL_SOCKET,SO_RCVBUF,&n,sizeof(n))) fail("rcvbuf");
    }
    if(connect(fd,(struct sockaddr *)&addr,sizeof(addr))) fail("connect");
    struct edge a,z;
    edge(&a);
    unsigned long long begin=ns(CLOCK_MONOTONIC),prev=begin,check_ns=0;
    if(write(fd,request,h)!=h) fail("request");
    unsigned i=0;
    for(;i<sizeof(hdr)-1;i++){
        load(fd,(unsigned char*)hdr+i,1);
        if(i>=3 && !memcmp(hdr+i-3,"\r\n\r\n",4)) break;
    }
    char *cl=strcasestr(hdr,"\r\nContent-Length:");
    if(!cl || !strstr(hdr,partial ? " 206 " : " 200 ") ||
       strtoul(cl+17,NULL,10)!=(partial?len:TOTAL)) {fprintf(stderr,"%s",hdr);fail("header");}
    if(partial) {
        char expected[96];
        snprintf(expected,sizeof(expected),"Content-Range: bytes %u-%u/%u",pos,pos+len-1,TOTAL);
        if(!strcasestr(hdr,expected)) fail("range");
    }
    unsigned count=0;
    for(unsigned done=0;done<len;) {
        unsigned n=len-done;
        if(n>block) n=block;
        if(paced && count%8==4) usleep(10000);
        load(fd,buf+done%DOSE,n);
        done+=n;
        if(done%DOSE==0 || done==len) {
            unsigned chunk=done%DOSE ? done%DOSE : DOSE;
            unsigned long long before=ns(CLOCK_MONOTONIC);
            verify(pos+done-chunk,chunk);
            check_ns+=ns(CLOCK_MONOTONIC)-before;
        }
        unsigned long long next=ns(CLOCK_MONOTONIC);
        gaps[count++]=next-prev;
        prev=next;
    }
    if(!early && read(fd,hdr,1)!=0) fail("EOF");
    close(fd);
    if(early) usleep(100000);
    edge(&z);
    printf("GET %s %u %u %u %llu %llu\n",argv[1],pos,len,i+1,prev-begin,check_ns);
    report(&a);report(&z);
    printf("GAPS");
    for(unsigned j=0;j<count;j++) printf(" %llu",gaps[j]);
    puts("\nEND-GET");
    return 0;
}
