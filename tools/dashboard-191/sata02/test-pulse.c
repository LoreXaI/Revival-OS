// SPDX-License-Identifier: GPL-3.0-or-later
// Synthetic syscall boundary. No paths, devices or clocks are accessed.
// Build this translation unit ALONE. See test-pulse.py.
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/fs.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <time.h>
#include <unistd.h>

#define BDF "/sys/devices/platform/pcie/pci0000:00/0000:01:00.0"
#define DISK BDF "/ata3/host1/target1:0:0/1:0:0:0/block/sdb"
#define ID "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
#define FAULT(name) (!strcmp(getenv("FAULT"),name))
static char path[PATH_MAX];
static int calls;
static uint64_t ticks=10000;
static int fake_open(const char *p,int flags)
{
    assert(strlen(p)<sizeof(path));
    strcpy(path,p);
    if (!strncmp(p,"/dev/",5)) {
        assert(!strcmp(p,"/dev/sdb3"));
        assert(flags==(O_RDONLY|O_DIRECT|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC));
        return 9;
    }
    assert(!(flags&(O_WRONLY|O_RDWR)));
    return 8;
}
static ssize_t fake_read(int fd,char *buf,size_t n)
{
    assert(fd==8);
    const char *s=NULL;
    if (strstr(path,"boot_id")) s="boot";
    else if (strstr(path,"/vendor")) s="0x11ab";
    else if (strstr(path,"/device/power")) s=FAULT("suspended")?"suspended":"active";
    else if (strstr(path,"/device") && !strcmp(path,BDF "/device")) s=FAULT("pci")?"0x0001":"0x7042";
    else if (strstr(path,"/port_no")) s=getenv("PORT");
    else if (strstr(path,"/partition")) s="3";
    else if (strstr(path,"/level")) s="raid1";
    else if (strstr(path,"/raid_disks")) s="2";
    else if (strstr(path,"/degraded")) s=FAULT("degraded")?"1":"0";
    else if (strstr(path,"/sync_action")) s=FAULT("resync") && calls>=2?"resync":"idle";
    else if (strstr(path,"/array_state")) s="clean";
    else if (strstr(path,"/device/state")) s="running";
    else if (strstr(path,"/state")) s="in_sync";
    else if (strstr(path,"/diskseq")) s="33";
    else if (strstr(path,"/power-1"))
        return snprintf(buf,n,"33 stats %s 0 w%s %d 0 null - 1 0 0 null 1 1\n",
                        FAULT("sleep")?"standby":"spinning",FAULT("wwid")?"bad":ID,
                        FAULT("stale")?85:99);
    else if (!strcmp(path,DISK "/sdb3/dev")) s="8:19";
    assert(s);
    return snprintf(buf,n,"%s\n",s);
}
static char *fake_realpath(const char *p,char *out)
{
    if (!strcmp(p,"/sys/block/sdb")) return strcpy(out,DISK);
    if (!strcmp(p,BDF "/driver")) return strcpy(out,"/sys/bus/pci/drivers/sata_mv");
    assert(!strcmp(p,"/sys/block/md0/md/rd1/block"));
    return strcpy(out,FAULT("role")?DISK "/sdb1":DISK "/sdb3");
}
static int fake_ioctl(int fd,unsigned long op,void *v)
{
    assert(fd==9);
    if (op==BLKGETDISKSEQ) *(uint64_t*)v=FAULT("swap") && calls>=3?34:33;
    else if (op==BLKGETSIZE64) *(uint64_t*)v=1024ULL*1024*1024;
    else { assert(op==BLKSSZGET); *(int*)v=512; }
    return 0;
}
static ssize_t fake_pread(int fd,void *p,size_t n,off_t pos)
{
    assert(fd==9 && n==4096 && (uintptr_t)p%4096==0);
    assert(calls<8 && pos==(atoi(getenv("PULSE"))*8+calls)*1024*1024);
    fprintf(stderr,"READ\n");
    memset(p,0x71,n);
    calls++;
    if (FAULT("slow")) ticks+=10;
    return FAULT("short")?100:4096;
}
#define geteuid() 0
#define setrlimit(r,s) ((void)(s),0)
#define open fake_open
#define read fake_read
#define close(fd) 0
#define realpath fake_realpath
#define lstat(p,s) ((void)(p),(void)(s),errno=ENOENT,FAULT("maintenance")?0:-1)
#define fstat(f,s) ((s)->st_mode=S_IFBLK,(s)->st_rdev=makedev(8,19),0)
#define flock(f,op) (FAULT("busy")?-1:0)
#define ioctl fake_ioctl
#define pread fake_pread
#define clock_gettime(id,t) ((t)->tv_sec=ticks/100,(t)->tv_nsec=ticks%100*10000000,0)
#define clock_nanosleep(id,mode,t,r) (ticks=(t)->tv_sec*100+(t)->tv_nsec/10000000,0)
#include "pulse.c"
