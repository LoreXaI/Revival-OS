/* SPDX-License-Identifier: GPL-3.0-or-later
 * Synthetic VersatilePB initramfs only. No path parameters, no real volume.
 */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <sys/mount.h>
#include <grp.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/wait.h>
#include <unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <dirent.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#define CHECK(x) do { if(!(x)) {printf("ANON_FAIL line=%d errno=%d\n", __LINE__,errno);exit(1);} } while(0)
static void directory(int named)
{
    DIR *d=opendir("/vol");
    CHECK(d);
    errno=0;
    for(struct dirent *e;(e=readdir(d));)
        CHECK(!strcmp(e->d_name,".") || !strcmp(e->d_name,"..") || (named && !strcmp(e->d_name,"control")) || !strcmp(e->d_name,"lost+found"));
    CHECK(!errno && !closedir(d));
}
/* Second local identity on the disposable filesystem, no network export. */
static void name_change(mode_t mode, int allowed)
{
    CHECK(!chmod("/vol",mode));
    pid_t pid=fork();
    CHECK(pid>=0);
    if(!pid) {
        CHECK(!setgroups(0,NULL) && !setgid(2345) && !setuid(2345));
        int rc=rename("/vol/control","/vol/moved");
        if(!allowed) {
            CHECK(rc<0 && (errno==EACCES || errno==EPERM));
        } else {
            CHECK(rc==0);
            int fd=open("/vol/control",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
            CHECK(fd>=0 && write(fd,"other",5)==5 && !close(fd));
        }
        _exit(0);
    }
    int status;
    CHECK(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0);
}
static void check_names(int rd)
{
    struct stat expected, now;
    CHECK(!fstat(rd,&expected));
    CHECK(!chown("/vol/control",0,0) && !chmod("/vol/control",0400));
    name_change(0755,0);
    name_change(01777,0);
    puts("NAMED_DENIED_0755_AND_STICKY");
    CHECK(!lstat("/vol/control",&now) && now.st_ino==expected.st_ino);
    name_change(0777,1);
    CHECK(!lstat("/vol/control",&now) && now.st_ino!=expected.st_ino &&
          now.st_uid==2345 && now.st_size==5);
    CHECK(!stat("/area/payload",&now) && now.st_dev==expected.st_dev &&
          now.st_ino==expected.st_ino && now.st_size==expected.st_size);
    puts("NAMED_SUBSTITUTION_0777_VIEW_STABLE_CLEANUP_VETO");
    /* Restore only the synthetic fixtures, after the simulated writer exits. */
    CHECK(!chmod("/vol",0755));
    CHECK(!rename("/vol/control","/vol/other"));
    CHECK(!rename("/vol/moved","/vol/control"));
    CHECK(!lstat("/vol/control",&now) && now.st_ino==expected.st_ino);
    CHECK(!lstat("/vol/other",&now) && now.st_size==5 && now.st_uid==2345);
    CHECK(!unlink("/vol/other"));
}
int main(void)
{
    setbuf(stdout,NULL);
    CHECK(getpid()>1 && getppid()==1 && !access("/fixture-only",F_OK));
    CHECK(!mount("/dev/sda","/vol","ext4",MS_NODEV|MS_NOSUID|MS_NOEXEC,NULL));
    CHECK(!mount("tmpfs","/area","tmpfs",MS_NODEV|MS_NOSUID|MS_NOEXEC,"size=1m,mode=0700"));
    directory(0);
    struct statvfs before,after;
    CHECK(!statvfs("/vol",&before));
    int anon=open("/vol",O_TMPFILE|O_EXCL|O_RDWR|O_CLOEXEC,0600);
    CHECK(anon>=0);
    static char data[65536];
    memset(data,0x45,sizeof(data));
    for(unsigned i=0;i<16;i++) CHECK(write(anon,data,sizeof(data))==sizeof(data));
    CHECK(!fsync(anon));
    struct stat s,t;
    CHECK(!fstat(anon,&s) && s.st_nlink==0 && s.st_size==(1<<20));
    directory(0);
    puts("ANON_EXT4_UNNAMED");
    int mountfile=open("/area/payload",O_CREAT|O_EXCL|O_WRONLY,0000);
    CHECK(mountfile>=0 && !close(mountfile));
    char src[64];
    snprintf(src,sizeof(src),"/proc/self/fd/%d",anon);
    CHECK(!stat(src,&t) && t.st_ino==s.st_ino);
    puts("ANON_FD_LOOKUP");
    CHECK(mount(src,"/area/payload",NULL,MS_BIND,NULL)<0 && errno==ENOENT);
    CHECK(!stat("/area/payload",&t) && t.st_dev!=s.st_dev && t.st_size==0);
    CHECK(!close(anon));
    sync();
    directory(0);
    CHECK(!statvfs("/vol",&after));
    CHECK(after.f_ffree==before.f_ffree && after.f_bfree==before.f_bfree);
    puts("ANON_BIND_ENOENT_RELEASED");

    /* Positive control on the isolated 64 MiB image only. */
    int fd=open("/vol/control",O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC,0600);
    CHECK(fd>=0);
    for(unsigned i=0;i<16;i++) CHECK(write(fd,data,sizeof(data))==sizeof(data));
    CHECK(!fchown(fd,1234,1234) && !fchmod(fd,0400) && !fsync(fd));
    CHECK(!fstat(fd,&s) && s.st_nlink==1 && s.st_size==(1<<20));
    snprintf(src,sizeof(src),"/proc/self/fd/%d",fd);
    CHECK(!mount(src,"/area/payload",NULL,MS_BIND,NULL));
    CHECK(!mount(NULL,"/area/payload",NULL,MS_BIND|MS_REMOUNT|MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC|MS_NOATIME,NULL));
    CHECK(!stat("/area/payload",&t) && t.st_ino==s.st_ino && t.st_dev==s.st_dev && t.st_nlink==1);
    CHECK(!statvfs("/area/payload",&after) && (after.f_flag&ST_RDONLY));
    CHECK(!statvfs("/vol",&after) && !(after.f_flag&ST_RDONLY));
    CHECK(open("/area/payload",O_WRONLY)<0 && errno==EROFS);
    CHECK(!close(fd));
    CHECK(!chmod("/area",0711));
    puts("NAMED_ONLY_VIEW_RO");
    pid_t pid=fork();
    CHECK(pid>=0);
    if(!pid) {
        CHECK(!setgroups(0,NULL) && !setgid(1234) && !setuid(1234));
        int handle=open("/area/payload",O_RDONLY|O_NOFOLLOW);
        CHECK(handle>=0);
        char got[sizeof(data)];
        CHECK(read(handle,got,sizeof(got))==sizeof(got) && !memcmp(got,data,sizeof(got)));
        CHECK(!close(handle));
        _exit(0);
    }
    int status;
    CHECK(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0);
    puts("NAMED_NONROOT_READ");
    int rd=open("/area/payload",O_RDONLY|O_NOFOLLOW);
    CHECK(rd>=0);
    for(unsigned i=0;i<16;i++) {
        char got[sizeof(data)];
        CHECK(read(rd,got,sizeof(got))==sizeof(got) && !memcmp(got,data,sizeof(got)));
    }
    directory(1);
    CHECK(umount("/area/payload")<0 && errno==EBUSY);
    puts("NAMED_BUSY_WHILE_OPEN");
    check_names(rd);
    CHECK(!close(rd) && !umount("/area/payload"));
    CHECK(!unlink("/area/payload") && !umount("/area"));
    CHECK(!unlink("/vol/control")); sync();
    directory(0);
    CHECK(!statvfs("/vol",&after));
    CHECK(after.f_ffree==before.f_ffree && after.f_bfree==before.f_bfree);
    CHECK(!umount("/vol"));
    puts("NAMED_RELEASED");
    return 0;
}
