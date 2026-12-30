/* Private supervisor for RX firmware. Never mounts or starts services.
 * Caller owns the service interlock, identity checks and independent deadline.
 * One open per exposure. End with Q after service drainage. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <sys/stat.h>
#include <unistd.h>
#include <sys/prctl.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"REJECT %d errno=%d\n",__LINE__,errno); exit(1); } } while (0)
#define CTL "/proc/revival_rx2"

static void idle(void)
{
    char s[32];
    int fd = open("/proc/fs/nfsd/threads",O_RDONLY|O_CLOEXEC);
    CHECK(fd>=0 && read(fd,s,sizeof(s))==2 && !memcmp(s,"0\n",2) && !close(fd));
}

#include <net/if.h>
#include <sys/sysmacros.h>

struct selection {
    uint32_t mode, id, maj, min;
    unsigned char uuid[16];
};
static void state(int ctl, unsigned mode, unsigned port)
{
    uint32_t r[7];
    CHECK(read(ctl,r,sizeof(r))==sizeof(r));
    CHECK(r[0]==0x52583032 && r[1]==mode && !r[2] && r[3]==port);
    if(port) printf("CB %u %u %u %u\n",port,r[4],r[5],r[6]);
}

static void reject(int ctl, struct selection bad, int code)
{
    CHECK(write(ctl,&bad,sizeof(bad))<0 && errno==code);
}

int main(int argc, char **argv)
{
    static const unsigned char uuid[16]={0x5a,0x72,0xd1,0x49,0xcc,0xea,0x40,0xf5,
        0x85,0xd5,0xf1,0x76,0xf4,0xe3,0xe5,0xaa};
    struct selection p={0};
    struct stat s;
    int file=-1;
    pid_t parent=getppid();
    CHECK(parent>1 && !prctl(PR_SET_PDEATHSIG,SIGTERM) && parent==getppid());
    CHECK(argc==3 || argc==5);
    unsigned mode=0;
    for(unsigned i=0;i<sizeof((unsigned[]){0,20,23,25,31,32})/sizeof(unsigned);i++){
        const unsigned modes[]={0,20,23,25,31,32};
        char tmp[8];
        snprintf(tmp,sizeof(tmp),"%u",modes[i]);
        if(!strcmp(argv[1],tmp)){ mode=modes[i]; break; }
    }
    CHECK(mode || !strcmp(argv[1],"0"));
    p.mode=mode;
    unsigned port=0;
    setbuf(stdout,NULL);
    alarm(120);
    if(mode==31 || mode==32){
        CHECK(argc==3 && (port=if_nametoindex(argv[2]))!=0);
        p.id=port;
    } else {
        idle();
        file=open(argv[2],O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        CHECK(file>=0 && !fstat(file,&s) && S_ISREG(s.st_mode) && s.st_nlink==1);
        p.id=file;
        if(argc==5){
            CHECK(!strcmp(argv[4],"5a72d149-ccea-40f5-85d5-f176f4e3e5aa"));
            CHECK(!strcmp(argv[3],"9:0") || !strcmp(argv[3],"9:31"));
            memcpy(p.uuid,uuid,16);
            p.maj=9;
            p.min=!strcmp(argv[3],"9:0")?0:31;
            CHECK(mode!=23 && s.st_dev==makedev(p.maj,p.min));
        } else CHECK(mode!=25);
    }
    int ctl=open(CTL,O_RDWR|O_CLOEXEC);
    CHECK(ctl>=0);
    state(ctl,0,0);
    CHECK(open(CTL,O_RDWR|O_CLOEXEC)<0 && errno==EBUSY);
    reject(ctl,(struct selection){.mode=24},EINVAL);
    reject(ctl,(struct selection){.mode=23,.id=UINT32_MAX},EBADF);
    reject(ctl,(struct selection){.mode=25,.id=ctl},EINVAL);
    reject(ctl,(struct selection){.mode=31,.id=if_nametoindex("lo")},ENODEV);
    if(!port) {
        struct selection bad=p;
        bad.uuid[0]^=1;
        reject(ctl,bad,EINVAL);
        bad=p;
        bad.min++;
        reject(ctl,bad,EINVAL);
    }
    CHECK(write(ctl,&p,sizeof(p))==sizeof(p));
    reject(ctl,p,EBUSY);
    state(ctl,mode,port);
    printf("ARMED %u\n",mode);
    char c;
    CHECK(read(0,&c,1)==1 && c=='Q');
    if(!port) idle();
    state(ctl,mode,port);
    CHECK(!close(ctl));
    if(!port) CHECK(!close(file));
    ctl=open(CTL,O_RDWR|O_CLOEXEC);
    CHECK(ctl>=0);
    state(ctl,0,0);
    CHECK(!close(ctl));
    puts("DISARMED");
    return 0;
}
