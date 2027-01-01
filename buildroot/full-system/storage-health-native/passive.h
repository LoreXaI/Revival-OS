/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef REVIVAL_HEALTH_PASSIVE_H
#define REVIVAL_HEALTH_PASSIVE_H

/* Experimental H3-only SAT16 CHECK POWER MODE. One command, no retry.
 * Scope: the two internal whole ATA disks already accepted by member(). */
#include <poll.h>
#include <scsi/sg.h>
#include <stdint.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/pidfd.h>
#include <sys/prctl.h>
#include <sys/sysmacros.h>
#include <time.h>

#ifndef BLKGETDISKSEQ
#define BLKGETDISKSEQ _IOR(0x12,128,uint64_t)
#endif

/* Child exit codes, separate from generic success and failure. */
enum { PASSIVE_UNKNOWN=40, PASSIVE_STANDBY, PASSIVE_SPINNING };

#include "../storage-power.h"
static int passive_class(enum storage_mode state)
{
    switch (state) {
    case DISK_STANDBY: case DISK_STANDBY_Y: return PASSIVE_STANDBY;
    case DISK_ACTIVE_NV_UP: case DISK_IDLE: case DISK_IDLE_A: case DISK_IDLE_B:
    case DISK_IDLE_C: case DISK_ACTIVE_OR_IDLE: return PASSIVE_SPINNING;
    default: return PASSIVE_UNKNOWN; /* Includes recognized NV_DOWN. */
    }
}

static bool passive_ready(const struct disk *d,dev_t dev)
{
    char id[32];
    return format(id,sizeof(id),"%u:%u",major(dev),minor(dev)) &&
        equal(d->dir,"dev",id) && unchanged(d) &&
        equal(d->dir,"removable","0") && equal(d->dir,"ro","0") &&
        equal(d->dir,"device/state","running") &&
        equal(d->dir,"device/power/control","on") &&
        equal(d->dir,"device/power/runtime_status","active");
}

static int passive_probe(const struct disk *d)
{
    struct stat expected,opened;
    char name[64];
    if (!valid_name(d->name) || !format(name,sizeof(name),"/dev/%s",d->name) ||
        !SAME(name,d->dev) || !digits(d->seq) || lstat(d->dev,&expected) ||
        !S_ISBLK(expected.st_mode) || !passive_ready(d,expected.st_rdev))
        return PASSIVE_UNKNOWN;
    int fd=open(d->dev,O_RDONLY|O_CLOEXEC|O_NONBLOCK|O_NOFOLLOW|O_NOCTTY);
    if (fd<0) return PASSIVE_UNKNOWN;
    int result=PASSIVE_UNKNOWN;
    uint64_t seq,expected_seq=strtoull(d->seq,NULL,10);
    if (!fstat(fd,&opened) && S_ISBLK(opened.st_mode) && opened.st_rdev==expected.st_rdev &&
        !ioctl(fd,BLKGETDISKSEQ,&seq) && seq==expected_seq && passive_ready(d,opened.st_rdev)) {
        enum storage_mode state=storage_check_power(fd,STORAGE_SAT16);
        if (state!=DISK_UNKNOWN && !ioctl(fd,BLKGETDISKSEQ,&seq) && seq==expected_seq &&
            passive_ready(d,opened.st_rdev)) result=passive_class(state);
    }
    return close(fd) ? PASSIVE_UNKNOWN : result;
}

static int64_t passive_now(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) return -1;
    return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}

/* Return only an on-time exit. No blocking wait on a stuck ioctl. */
static bool passive_done(int pidfd,int64_t until)
{
    struct pollfd p={.fd=pidfd,.events=POLLIN};
    while (!stopped) {
        int64_t t=passive_now();
        if (t<0 || t>=until) break;
        int n=poll(&p,1,(int)(until-t));
        if (n<0 && errno==EINTR) continue;
        t=passive_now();
        return !stopped && n==1 && (p.revents&POLLIN) && t>=0 && t<until;
    }
    return false;
}

static char *health_passive(struct disk *d)
{
    int64_t start=passive_now();
    if (stopped || start<0) return "unknown";
    /* Separate lock, inherited by this worker only. If the task is still in
     * uninterruptible sleep after SIGKILL, new probes must not accumulate. */
    int lease=open(RUN "/passive.lock",O_CREAT|O_RDWR|O_CLOEXEC|O_NONBLOCK|O_NOFOLLOW,0600);
    if (lease<0) return "unknown";
    struct stat st;
    if (fstat(lease,&st) || !S_ISREG(st.st_mode) || st.st_uid!=geteuid() ||
        st.st_nlink!=1 || flock(lease,LOCK_EX|LOCK_NB)) {
        close(lease);
        return "unknown";
    }
    pid_t parent=getpid(), child=fork();
    if (child==0) {
        if (prctl(PR_SET_PDEATHSIG,SIGKILL,0,0,0) || getppid()!=parent ||
            dup2(lease,3)!=3 || close_range(0,2,0) || close_range(4,~0U,0) ||
            signal(SIGTERM,SIG_DFL)==SIG_ERR || stopped)
            _exit(PASSIVE_UNKNOWN);
        _exit(passive_probe(d));
    }
    close(lease);
    if (child<0) return "unknown";
    int status,pfd=pidfd_open(child,0);
    if (pfd<0) {
        /* Single-threaded sampler, no other child reaper. */
        if (waitpid(child,&status,WNOHANG)==0) {
            kill(child,SIGKILL);
            (void)waitpid(child,&status,WNOHANG);
        }
        return "unknown";
    }
    bool ok=passive_done(pfd,start+4000);
    if (!ok) {
        if (stopped || pidfd_send_signal(pfd,SIGTERM,NULL,0) ||
            !passive_done(pfd,start+5000))
            (void)pidfd_send_signal(pfd,SIGKILL,NULL,0);
    }
    close(pfd);
    if (waitpid(child,&status,WNOHANG)!=child || !ok || stopped || !WIFEXITED(status))
        return "unknown";
    if (WEXITSTATUS(status)==PASSIVE_STANDBY) return "standby";
    if (WEXITSTATUS(status)==PASSIVE_SPINNING) return "spinning";
    return "unknown";
}
#endif
