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
#define CTL "/proc/revival_rx"

static void idle(void)
{
    char s[32];
    int fd = open("/proc/fs/nfsd/threads",O_RDONLY|O_CLOEXEC);
    CHECK(fd>=0 && read(fd,s,sizeof(s))==2 && !memcmp(s,"0\n",2) && !close(fd));
}

static void state(int ctl,unsigned mode)
{
    uint32_t reply[3];
    CHECK(read(ctl,reply,sizeof(reply))==sizeof(reply));
    CHECK(reply[0]==0x52583031 && reply[1]==mode && !reply[2]);
}

static int command(int ctl,int file,unsigned mode)
{
    uint32_t args[2]={mode,(uint32_t)file};
    return write(ctl,args,sizeof(args));
}

int main(int argc,char **argv)
{
    struct stat s;
    pid_t parent=getppid();
    CHECK(!prctl(PR_SET_PDEATHSIG,SIGTERM) && parent==getppid());
    CHECK(argc==3);
    int mode=!strcmp(argv[1],"23")?23:!strcmp(argv[1],"20")?20:!strcmp(argv[1],"0")?0:-1;
    CHECK(mode>=0);
    setbuf(stdout,NULL);
    alarm(120);
    idle();
    int file=open(argv[2],O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    CHECK(file>=0 && !fstat(file,&s) && S_ISREG(s.st_mode) && s.st_nlink==1);
    int ctl=open(CTL,O_RDWR|O_CLOEXEC);
    CHECK(ctl>=0);
    state(ctl,0);
    CHECK(open(CTL,O_RDWR|O_CLOEXEC)<0 && errno==EBUSY);
    CHECK(command(ctl,file,24)<0 && errno==EINVAL);
    CHECK(command(ctl,file,25)<0 && errno==EINVAL);
    CHECK(command(ctl,-1,23)<0 && errno==EBADF);
    CHECK(command(ctl,ctl,23)<0 && errno==EINVAL);
    if(mode){
        CHECK(command(ctl,file,mode)==8);
        CHECK(command(ctl,file,mode==20?23:20)<0 && errno==EBUSY);
    }
    state(ctl,mode);
    printf("ARMED %u\n",mode);
    char c;
    CHECK(read(0,&c,1)==1 && c=='Q');
    idle();
    state(ctl,mode);
    CHECK(!close(ctl) && !close(file));
    ctl=open(CTL,O_RDWR|O_CLOEXEC);
    CHECK(ctl>=0);
    state(ctl,0);
    CHECK(!close(ctl));
    puts("DISARMED");
    return 0;
}
