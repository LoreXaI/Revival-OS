// SPDX-License-Identifier: GPL-3.0-or-later
// QEMU ARM926 initramfs fixture. Only the VFS access checks are exercised.
// IDs and data are synthetic. Each child runs one unprivileged case.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <string.h>

enum { SHARED=5201, LAB=5202, GROUP=5301, USERS=5302, TEST=5303 };
struct subject { const char *label; uid_t uid; gid_t gid; gid_t extra; };
static const struct subject who[] = {
    {"common", SHARED, GROUP, 0},
    {"common_plus_users", SHARED, GROUP, USERS},
    {"distinct_plus_users", LAB, TEST, USERS},
    {"common_uid_only", SHARED, USERS, 0}
};
struct fixture {
    const char *label; uid_t uid; gid_t gid; mode_t dir, file;
    int access[4];  // R=1, W=2
};
static const struct fixture cases[] = {
    {"shared_read", 0, GROUP, 0750, 0640, {1,1,0,0}},
    {"shared_owner", SHARED, GROUP, 0700, 0600, {3,3,0,3}},
    {"users_rw", 0, USERS, 0770, 0660, {0,3,3,3}},
    {"separate_read", 0, TEST, 0750, 0640, {0,0,1,0}}
};
static void must(int ok) { if (!ok) { perror("fixture"); _exit(80); } }
static int mode(int flag) {
    int fd=open("sample/data", flag|O_NOFOLLOW);
    if (fd<0) { must(errno==EACCES); return 0; }
    char c='x';
    if (flag==O_RDONLY) must(read(fd,&c,1)==1 && c=='x');
    else must(write(fd,&c,1)==1);
    must(close(fd)==0);
    return 1;
}
static void run(const struct fixture *f, int n) {
    const struct subject *s=&who[n];
    pid_t pid=fork();
    must(pid>=0);
    if (!pid) {
        must(setgroups(s->extra ? 1 : 0,&s->extra)==0);
        must(setgid(s->gid)==0 && setuid(s->uid)==0);
        must(geteuid()==s->uid && getegid()==s->gid);
        int r=mode(O_RDONLY), w=mode(O_WRONLY);
        _exit(r+2*w);
    }
    int status;
    must(waitpid(pid,&status,0)==pid && WIFEXITED(status));
    int value=WEXITSTATUS(status);
    must(value==f->access[n]);
    printf("DAC %s %s %d %d\n",f->label,s->label,value&1,value>>1);
}
int main(int argc, char **argv) {
    if (argc!=2 || strcmp(argv[1],"--guest-initramfs") || getppid()!=1 || geteuid()!=0) return 2;
    umask(0);
    must(mount("tmpfs","/fixture","tmpfs",MS_NOSUID|MS_NODEV|MS_NOEXEC,"size=1m,mode=0755")==0);
    must(chdir("/fixture")==0);
    for (size_t j=0;j<sizeof(cases)/sizeof(*cases);j++) {
        const struct fixture *f=&cases[j];
        must(mkdir("sample",0700)==0);
        int fd=open("sample/data",O_CREAT|O_EXCL|O_WRONLY,0600);
        must(fd>=0 && write(fd,"x",1)==1 && fchown(fd,f->uid,f->gid)==0);
        must(fchmod(fd,f->file)==0 && close(fd)==0);
        must(chown("sample",f->uid,f->gid)==0 && chmod("sample",f->dir)==0);
        for (int n=0;n<4;n++) run(f,n);
        must(unlink("sample/data")==0 && rmdir("sample")==0);
    }
    must(chdir("/")==0 && umount("/fixture")==0);
    puts("DAC_CLEAN");
    return 0;
}
