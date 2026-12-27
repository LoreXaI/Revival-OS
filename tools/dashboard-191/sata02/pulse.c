// SPDX-License-Identifier: GPL-3.0-or-later
// SATA-02, B only. One pulse per explicit grant. No daemon or product API.
// Arguments: sdX3 role diskseq ataN port_no identity_sha256 pulse boot_id deadline_cs
// stdin: B ACTIVE-IO <pulse> <identity_sha256> <deadline_cs> newline
// B must verify the whole led.py snapshot BEFORE and AFTER, and stop on doubt.
// Cached spindle evidence cannot preclude firmware standby between checks.
// Even a direct read can wake a disk or delay standby. No ATA power probes.
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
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

#ifndef BLKGETDISKSEQ
#define BLKGETDISKSEQ _IOR(0x12,128,uint64_t)
#endif
#define MD "/sys/block/md0/md"
#define HEALTH "/run/revival-storage-health"
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"STOP %d\n",__LINE__); exit(2); } } while (0)
#define FORMAT(b,...) do { int n_ = snprintf(b,sizeof(b),__VA_ARGS__); CHECK(n_>0 && (size_t)n_<sizeof(b)); } while (0)

static uint64_t number(const char *s)
{
    CHECK(*s && strspn(s,"0123456789")==strlen(s));
    errno=0;
    uint64_t v=strtoull(s,NULL,10);
    CHECK(!errno);
    return v;
}

static uint64_t now_cs(void)
{
    struct timespec t;
    CHECK(clock_gettime(CLOCK_BOOTTIME,&t)==0);
    return (uint64_t)t.tv_sec*100+t.tv_nsec/10000000;
}

static const char *value(const char *base,const char *suffix)
{
    static char buf[512];
    char path[PATH_MAX];
    FORMAT(path,"%s/%s",base,suffix);
    int f=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    CHECK(f>=0);
    ssize_t n=read(f,buf,sizeof(buf));
    CHECK(n>1 && n<(ssize_t)sizeof(buf) && buf[n-1]=='\n' && !memchr(buf,0,n));
    CHECK(!close(f));
    buf[n-1]=0;
    return buf;
}

static void same(const char *base,const char *suffix,const char *expected)
{
    CHECK(!strcmp(value(base,suffix),expected));
}

static void absent(const char *p)
{
    struct stat s;
    CHECK(lstat(p,&s)<0 && errno==ENOENT);
}

static void guard(char **a,const char *disk,const char *member,int fd)
{
    char path[PATH_MAX],resolved[PATH_MAX];
    same(MD,"level","raid1");
    const char *state=value(MD,"array_state");
    CHECK(!strcmp(state,"clean") || !strcmp(state,"active-idle"));
    same(MD,"raid_disks","2");
    same(MD,"degraded","0");
    same(MD,"sync_action","idle");
    same(MD "/rd0","state","in_sync");
    same(MD "/rd1","state","in_sync");
    FORMAT(path,MD "/rd%s/block",a[2]);
    CHECK(realpath(path,resolved) && !strcmp(resolved,member));
    same(disk,"diskseq",a[3]);
    same(disk,"device/power/runtime_status","active");
    absent("/run/revival-supervision/shutdown");
    absent("/run/revival-supervision/maintenance");
    absent("/run/revival-storage-maintenance/active");
    absent(HEALTH "/stopping");
    // Match the native role cache (revival-storage-health), including its
    // kernel disk generation and unique WWID hash. Refuse truncated updates.
    char row[512],key[66];
    FORMAT(path,"power-%s",a[2]);
    FORMAT(row,"%s",value(HEALTH,path));
    FORMAT(key,"w%s",a[6]);
    char *fields[15], *rest=row;
    for (int i=0;i<15;i++) {
        fields[i]=strsep(&rest," ");
        CHECK(fields[i] && *fields[i]);
    }
    CHECK(!rest && !strcmp(fields[0],a[3]) && !strcmp(fields[2],"spinning") &&
          !strcmp(fields[4],key));
    uint64_t probe=number(fields[5]), now=now_cs();
    CHECK(probe<=now/100 && now-probe*100<1500 && now<number(a[9]));
    CHECK(!strcmp(value(disk,"device/state"),"running"));
    if (fd>=0) {
        uint64_t seq;
        CHECK(!ioctl(fd,BLKGETDISKSEQ,&seq) && seq==number(a[3]));
    }
}

int main(int argc,char **a)
{
    struct rlimit zero={0,0};
    CHECK(argc==10 && geteuid()==0 && !setrlimit(RLIMIT_CORE,&zero));
    CHECK(strlen(a[1])==4 && !strncmp(a[1],"sd",2) && a[1][2]>='a' &&
          a[1][2]<='z' && a[1][3]=='3');
    CHECK(strlen(a[2])==1 && number(a[2])<=1 && number(a[3])>0);
    CHECK(!strncmp(a[4],"ata",3) && number(a[4]+3)>0);
    CHECK(strlen(a[6])==64 && strspn(a[6],"0123456789abcdef")==64);
    uint64_t pulse=number(a[7]);
    CHECK(pulse>=1 && pulse<=3 && !strcmp(a[5],pulse==1?"1":"2"));
    same("/proc/sys/kernel/random","boot_id",a[8]);
    uint64_t deadline=number(a[9]), start=now_cs();
    CHECK(deadline>start && deadline-start<=300);
    char grant[144],input[144];
    FORMAT(grant,"B ACTIVE-IO %s %s %s\n",a[7],a[6],a[9]);
    CHECK(fgets(input,sizeof(input),stdin) && !strcmp(grant,input));
    CHECK(now_cs()+80<deadline);
    char disk[PATH_MAX],path[PATH_MAX],member[PATH_MAX],controller[PATH_MAX];
    FORMAT(path,"/sys/block/%.3s",a[1]);
    CHECK(realpath(path,disk) && !strncmp(disk,"/sys/devices/",13) && strstr(disk,"/pci0000:00/"));
    FORMAT(member,"%s/%s",disk,a[1]);
    FORMAT(path,"/%s/",a[4]);
    const char *ata=strstr(disk,path);
    CHECK(ata && !strstr(disk,"/usb"));
    FORMAT(controller,"%.*s",(int)(ata-disk),disk);
    same(controller,"vendor","0x11ab");
    same(controller,"device","0x7042");
    char driver[PATH_MAX];
    FORMAT(path,"%s/driver",controller);
    CHECK(realpath(path,driver) && !strcmp(driver,"/sys/bus/pci/drivers/sata_mv"));
    FORMAT(path,"%s/ata_port/%s/port_no",a[4],a[4]);
    same(controller,path,a[5]);
    same(member,"partition","3");
    // Serialize the laboratory reader across BOTH members without creating
    // a lock file, touching the array data or blocking the storage guard.
    int lease=open(MD,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    CHECK(lease>=0 && !flock(lease,LOCK_EX|LOCK_NB));
    guard(a,disk,member,-1);
    CHECK(now_cs()+80<deadline);
    FORMAT(path,"/dev/%s",a[1]);
    int fd=open(path,O_RDONLY|O_DIRECT|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    struct stat st;
    CHECK(fd>=0 && !fstat(fd,&st) && S_ISBLK(st.st_mode));
    FORMAT(path,"%u:%u",major(st.st_rdev),minor(st.st_rdev));
    same(member,"dev",path);
    uint64_t size;
    int logical;
    CHECK(!ioctl(fd,BLKGETSIZE64,&size) && size>=64ULL*1024*1024);
    CHECK(!ioctl(fd,BLKSSZGET,&logical) && (logical==512 || logical==4096));
    static unsigned char page[4096] __attribute__((aligned(4096)));
    uint64_t times[8];
    start=now_cs();
    CHECK(start+80<deadline);
    for (int i=0;i<8;i++) {
        uint64_t due=start+10*i;
        struct timespec when={due/100,(long)(due%100)*10000000L};
        CHECK(!clock_nanosleep(CLOCK_BOOTTIME,TIMER_ABSTIME,&when,NULL));
        guard(a,disk,member,fd);
        times[i]=now_cs();
        CHECK(times[i]>=due && times[i]<=due+2 && times[i]<deadline);
        off_t offset=(off_t)(8+(pulse-1)*8+i)*1024*1024;
        ssize_t got=pread(fd,page,sizeof(page),offset);
        explicit_bzero(page,sizeof(page));
        CHECK(got==sizeof(page) && now_cs()<=due+5);
    }
    guard(a,disk,member,fd);
    CHECK(!close(fd));
    CHECK(!close(lease));
    printf("{\"direct_ro\":true,\"reads_cs\":[");
    for (int i=0;i<8;i++) printf("%s%llu",i?",":"",(unsigned long long)times[i]);
    puts("]}");
    return fflush(stdout) ? 2 : 0;
}
