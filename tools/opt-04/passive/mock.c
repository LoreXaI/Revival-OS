/* SPDX-License-Identifier: GPL-3.0-or-later */
/* No device or sysfs. The only file here is the lock in an empty private cwd. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <scsi/sg.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/pidfd.h>
#ifndef _PIDFD_H
#define _PIDFD_H
#endif
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#define BLKGETDISKSEQ _IOR(0x12,128,uint64_t)
#define RUN "."
#define SAME(a,b) (strcmp((a),(b))==0)
struct disk { const char *name, *dir, *dev, *seq; };
static struct disk disk={"sdb","synthetic","/dev/sdb","210"};
static volatile sig_atomic_t stopped;
static volatile struct observations { unsigned opens, probes, seqs, checked; } *obs;
enum scenario {
    NORMAL, AUTO_PM, REMOVABLE, READ_ONLY, BUSY, UNKNOWN, SPIN, GONE, SUSPEND, OFFLINE, STALE, TOKEN, WRONG_DEV,
    STALE_OPEN, PM_OPEN, ERROR_IO, CHANGED, TIMEOUT, HOLD, TERM
};
static enum scenario mode;
static unsigned signals;
static int device = -1;

#define format(a,b,...) ((size_t)snprintf(a,b,__VA_ARGS__)<(b))
static bool digits(const char *v) { return SAME(v,"210"); }
static bool valid_name(const char *v) { return SAME(v,"sdb"); }
static bool equal(const char *dir,const char *k,const char *v)
{
    assert(SAME(dir,"synthetic"));
    if (SAME(k,"dev")) return SAME(v,"8:16");
    if (SAME(k,"device/power/control")) return SAME(v,"on") && mode!=AUTO_PM;
    if (SAME(k,"ro")) return SAME(v,"0") && mode!=READ_ONLY;
    if (SAME(k,"removable")) return SAME(v,"0") && mode!=REMOVABLE;
    if (SAME(k,"device/state")) return SAME(v,"running") && mode!=OFFLINE;
    assert(SAME(k,"device/power/runtime_status") && SAME(v,"active"));
    return mode!=SUSPEND && !(mode==PM_OPEN && obs->opens);
}
static bool unchanged(const struct disk *d)
{
    return d==&disk && mode!=STALE;
}
static int fake_lstat(const char *path,struct stat *st)
{
    assert(SAME(path,disk.dev));
    st->st_mode = mode==GONE ? S_IFREG : S_IFBLK;
    st->st_rdev = makedev(8,16);
    return 0;
}
static int fake_open(const char *path,int flags,...)
{
    if (SAME(path,"./passive.lock"))
        return open("./passive.lock",flags,0600);
    assert(SAME(path,disk.dev) && flags==(O_RDONLY|O_CLOEXEC|O_NONBLOCK|O_NOFOLLOW|O_NOCTTY));
    obs->opens++;
    if (mode==BUSY) return -1;
    assert(getppid()!=1);
    int sig=0;
    assert(!prctl(PR_GET_PDEATHSIG,&sig) && sig==SIGKILL);
    for (int i=0;i<16;++i)
        if (i!=3) assert(fcntl(i,F_GETFD)<0 && errno==EBADF);
    assert(fcntl(3,F_GETFD)>=0);
    obs->checked++;
    device=memfd_create("mock",MFD_CLOEXEC);
    return device;
}
static int fake_fstat(int fd,struct stat *st)
{
    if (fd!=device) return fstat(fd,st);
    st->st_mode=S_IFBLK;
    st->st_rdev=makedev(8,mode==WRONG_DEV ? 17 : 16);
    return 0;
}
static void valid(sg_io_hdr_t *io)
{
    memset(io->sbp,0,io->mx_sb_len);
    io->status=2;
    io->masked_status=1;
    io->driver_status=8;
    io->info=SG_INFO_CHECK;
    io->sb_len_wr=22;
    unsigned char *s=io->sbp;
    s[0]=0x72; s[1]=1; s[3]=0x1d; s[7]=14; s[8]=9; s[9]=12;
    s[21]=0x50;
}
static int fake_ioctl(int fd,unsigned long req,void *arg)
{
    assert(fd==device);
    if (req==BLKGETDISKSEQ) {
        obs->seqs++;
        if (mode==TOKEN) return -1;
        *(uint64_t *)arg=mode==STALE_OPEN || (mode==CHANGED && obs->probes) ? 211 : 210;
        return 0;
    }
    assert(req==SG_IO);
    sg_io_hdr_t *io=arg;
    unsigned char cmd[16]={0x85,6,0x2c,[14]=0xe5};
    assert(io->interface_id=='S' && io->dxfer_direction==SG_DXFER_NONE &&
           !io->dxfer_len && !io->dxferp && !io->flags && io->timeout==60000 &&
           io->mx_sb_len==64 && io->cmd_len==16 && !memcmp(io->cmdp,cmd,16));
    if (mode==TIMEOUT || mode==HOLD) signal(SIGTERM,SIG_IGN);
    obs->probes++;
    if (mode==TIMEOUT || mode==HOLD) for (;;) pause();
    if (mode==ERROR_IO) return -1;
    valid(io);
    io->sbp[13]=mode==SPIN ? 0xff : mode==UNKNOWN ? 0x40 : 0;
    return 0;
}
static int fake_poll(struct pollfd *p,nfds_t n,int ms)
{
    if (mode==TERM) {
        stopped=1;
        errno=EINTR;
        return -1;
    }
    if (mode==TIMEOUT) {
        assert(ms>0 && ms<=(signals?5000:4000));
        return poll(p,n,60);
    }
    return poll(p,n,ms);
}
static int fake_signal(int fd,int sig,siginfo_t *si,unsigned flags)
{
    if (mode==TIMEOUT) {
        assert(sig==(signals ? SIGKILL : SIGTERM));
        signals++;
    }
    return pidfd_send_signal(fd,sig,si,flags);
}
#define open fake_open
#define lstat fake_lstat
#define fstat fake_fstat
#define ioctl fake_ioctl
#define poll fake_poll
#define pidfd_send_signal fake_signal
#include "passive.h"
#undef open
#undef lstat
#undef fstat
#undef ioctl
#undef poll
#undef pidfd_send_signal

static int passive_result(const sg_io_hdr_t *io)
{
    return passive_class(storage_sat_result(io));
}
static void decode(void)
{
    unsigned char s[64];
    sg_io_hdr_t io={.sbp=s,.mx_sb_len=sizeof(s)};
    valid(&io);
    for (unsigned i=0;i<256;++i) {
        s[13]=i;
        int expected=i<=1?PASSIVE_STANDBY:
            (i==0x41 || (i>=0x80 && i<=0x83) || i==0xff)?PASSIVE_SPINNING:PASSIVE_UNKNOWN;
        assert(storage_sat_result(&io)==((expected!=PASSIVE_UNKNOWN || i==0x40)?(int)i:-1));
        assert(passive_result(&io)==expected);
    }
    valid(&io);
    for (unsigned i=0;i<22;++i) {
        io.sb_len_wr=i;
        assert(passive_result(&io)==PASSIVE_UNKNOWN);
    }
    valid(&io);
    int bytes[]={0,1,2,3,7,8,9,10,11,21};
    for (size_t i=0;i<sizeof(bytes)/sizeof(bytes[0]);++i) {
        s[bytes[i]]^=1;
        assert(passive_result(&io)==PASSIVE_UNKNOWN);
        s[bytes[i]]^=1;
    }
    for (int i=0;i<256;++i) {
        s[21]=i;
        assert((passive_result(&io)==PASSIVE_STANDBY)==((i&0xe9)==0x40));
    }
    valid(&io);
#define REJECT(field,bad) do { sg_io_hdr_t changed=io; changed.field=bad; \
    assert(passive_result(&changed)==PASSIVE_UNKNOWN); } while(0)
    REJECT(status,0); REJECT(masked_status,0); REJECT(driver_status,0); REJECT(host_status,1);
    REJECT(msg_status,1); REJECT(info,0); REJECT(resid,1); REJECT(sb_len_wr,65);
    puts("PASS 256 power values, 256 ATA status bytes, truncations and malformed replies");
}
static void verify(enum scenario test,const char *want,unsigned opens,unsigned calls)
{
    *obs=(struct observations){0};
    mode=test;
    assert(SAME(health_passive(&disk),want));
    assert(obs->opens==opens && obs->probes==calls);
    if (calls) assert(obs->checked==1);
}
static void interrupted_parent(void)
{
    mode=HOLD;
    *obs=(struct observations){0};
    assert(!prctl(PR_SET_CHILD_SUBREAPER,1));
    pid_t p=fork();
    assert(p>=0);
    if (!p) { (void)health_passive(&disk); _exit(2); }
    for (unsigned i=0;i<500 && !obs->probes;i++) usleep(1000);
    assert(obs->probes==1);
    int lease=open("./passive.lock",O_RDWR);
    assert(lease>=0 && flock(lease,LOCK_EX|LOCK_NB)<0 && errno==EWOULDBLOCK);
    assert(SAME(health_passive(&disk),"unknown") && obs->probes==1);
    assert(!kill(p,SIGKILL));
    int status;
    assert(waitpid(p,&status,0)==p && WIFSIGNALED(status));
    assert(waitpid(-1,&status,0)>0 && WIFSIGNALED(status) && WTERMSIG(status)==SIGKILL);
    assert(!flock(lease,LOCK_EX|LOCK_NB));
    close(lease);
}
int main(int argc,char **argv)
{
    decode();
    if (argc==2 && SAME(argv[1],"decode")) return 0;
    alarm(8);
    obs=mmap(NULL,sizeof(*obs),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    assert(obs!=MAP_FAILED);
    int fd=memfd_create("fixture",0);
    assert(fd>=0);
    for (int i=4;i<16;++i) assert(dup2(fd,i)==i);
    verify(NORMAL,"standby",1,1);
    verify(SPIN,"spinning",1,1);
    verify(UNKNOWN,"unknown",1,1);
    verify(AUTO_PM,"unknown",0,0);
    verify(READ_ONLY,"unknown",0,0);
    verify(REMOVABLE,"unknown",0,0);
    verify(BUSY,"unknown",1,0);
    verify(GONE,"unknown",0,0);
    verify(SUSPEND,"unknown",0,0);
    verify(OFFLINE,"unknown",0,0);
    verify(STALE,"unknown",0,0);
    verify(TOKEN,"unknown",1,0);
    verify(WRONG_DEV,"unknown",1,0);
    verify(STALE_OPEN,"unknown",1,0);
    verify(PM_OPEN,"unknown",1,0);
    verify(ERROR_IO,"unknown",1,1);
    verify(CHANGED,"unknown",1,1);
    verify(TIMEOUT,"unknown",1,1);
    assert(signals==2);
    int status;
    while (waitpid(-1,&status,0)>0) {}
    interrupted_parent();
    verify(NORMAL,"standby",1,1);
    mode=TERM;
    assert(SAME(health_passive(&disk),"unknown") && stopped);
    while (waitpid(-1,&status,0)>0) {}
    puts("PASS process, custody, cancellation, identity, PM, SG_IO and mock timeout");
    return 0;
}
