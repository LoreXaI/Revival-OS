/* SPDX-License-Identifier: GPL-3.0-or-later
 * OPT-04. Fixed target and pins. No call to the sampler or to a device.
 * Monitor and worker hold the same exclusive directory lock. Only the
 * worker publishes a mount. If either dies the survivor retires it. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mount.h>
#include <sys/pidfd.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "pins.h"

#define HEALTH "/usr/sbin/revival-storage-health-c"
#define WORK "/run/opt-04"
#define SAMPLE "/run/revival-storage-health/sample.lock"
#define RAID "/run/revival-raid-startup.lock"
#define STOPPING "/run/revival-storage-health/stopping"
#define FLAGS (O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK)
static volatile sig_atomic_t stopped;
static void cancel(int sig) { stopped=sig; }
static int64_t now(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_BOOTTIME,&t)) return -1;
    return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static int remaining(int64_t until)
{
    int64_t t=now();
    return t<0 || t>=until ? 0 : (int)(until-t);
}
static unsigned mount_id(int fd)
{
    char path[64],line[128];
    snprintf(path,sizeof(path),"/proc/self/fdinfo/%d",fd);
    FILE *f=fopen(path,"re");
    if (!f) return 0;
    unsigned id=0;
    while (fgets(line,sizeof(line),f))
        if (sscanf(line,"mnt_id: %u",&id)==1) break;
    fclose(f);
    return id;
}
static bool same(int a,int b)
{
    struct stat s,t;
    return !fstat(a,&s) && !fstat(b,&t) && s.st_dev==t.st_dev && s.st_ino==t.st_ino;
}
static bool binary(int fd,const unsigned char *data,size_t size)
{
    struct stat s;
    if (fstat(fd,&s) || s.st_mode!=(S_IFREG|0755) || s.st_uid || s.st_gid ||
        s.st_nlink!=1 || s.st_size!=(off_t)size) return false;
    unsigned char buf[4096];
    for (size_t pos=0; pos<size;) {
        size_t n=size-pos<sizeof(buf) ? size-pos : sizeof(buf);
        if (pread(fd,buf,n,pos)!=(ssize_t)n || memcmp(buf,data+pos,n)) return false;
        pos+=n;
    }
    return true;
}
static bool initial_ns(void)
{
    struct stat a,b;
    return !stat("/proc/1/ns/mnt",&a) && !stat("/proc/self/ns/mnt",&b) &&
           a.st_dev==b.st_dev && a.st_ino==b.st_ino;
}
static bool private_root(unsigned id)
{
    FILE *f=fopen("/proc/self/mountinfo","re");
    if (!f) return false;
    char line[8192], root[64], point[PATH_MAX];
    unsigned n;
    bool ok=false;
    while (fgets(line,sizeof(line),f)) {
        if (!strchr(line,'\n') ||
            sscanf(line,"%u %*s %*s %63s %4095s",&n,root,point)!=3) { ok=false; break; }
        if (!strcmp(point,HEALTH)) { ok=false; break; }
        if (n==id)
            ok=!strcmp(root,"/") && !strcmp(point,"/") &&
                !strstr(line," shared:") && strstr(line," - ext4 ");
    }
    ok=ok && !ferror(f);
    fclose(f);
    return ok;
}
struct slot {
    int base, src, tree;
    unsigned root_id, trial_id, ram_id;
};
static bool prepare(struct slot *s)
{
    struct stat st;
    struct statfs fs;
    struct statvfs v;
    int dir=open(WORK,FLAGS|O_DIRECTORY);
    int root=open("/",FLAGS|O_DIRECTORY);
    int run=open("/run",FLAGS|O_DIRECTORY);
    s->root_id=mount_id(root);
    unsigned ram=s->ram_id=mount_id(run);
    if (!initial_ns() || !ram || !s->root_id || !private_root(s->root_id) ||
        fstatvfs(root,&v) || !(v.f_flag&ST_RDONLY) ||
        fstatfs(dir,&fs) || fs.f_type!=0x01021994 || mount_id(dir)!=ram ||
        fstat(dir,&st) || st.st_uid || st.st_gid || st.st_mode!=(S_IFDIR|0700) ||
        flock(dir,LOCK_EX|LOCK_NB)) return false;
    s->base=open(HEALTH,FLAGS);
    s->src=openat(dir,"health",FLAGS);
    if (mount_id(s->base)!=s->root_id || mount_id(s->src)!=ram ||
        !binary(s->base,ref,sizeof(ref)) || !binary(s->src,trial,sizeof(trial)) ||
        fstatvfs(s->src,&v) || v.f_flag&ST_NOEXEC) return false;
    s->tree=open_tree(s->src,"",OPEN_TREE_CLONE|OPEN_TREE_CLOEXEC|AT_EMPTY_PATH);
    struct mount_attr attr={.attr_set=MOUNT_ATTR_RDONLY|MOUNT_ATTR_NOSUID|MOUNT_ATTR_NODEV,
                            .propagation=MS_PRIVATE};
    if (s->tree<0 || mount_setattr(s->tree,"",AT_EMPTY_PATH,&attr,sizeof(attr))) return false;
    s->trial_id=mount_id(s->tree);
    return s->trial_id && s->trial_id!=ram && s->trial_id!=s->root_id && same(s->tree,s->src);
}
static int lock(const struct slot *s,const char *file)
{
    if (!strcmp(file,SAMPLE)) {
        int dir=open("/run/revival-storage-health",FLAGS|O_DIRECTORY);
        struct stat d;
        if (dir<0) return -1;
        bool ok=mount_id(dir)==s->ram_id && !fstat(dir,&d) && !d.st_uid && !(d.st_mode&0022);
        close(dir);
        if (!ok) return -1;
    }
    int fd=open(file,FLAGS);
    struct stat st;
    struct statfs fs;
    if (fd>=0 && mount_id(fd)==s->ram_id && !fstat(fd,&st) && S_ISREG(st.st_mode) && !st.st_uid &&
        st.st_nlink==1 && !(st.st_mode&0022) && !fstatfs(fd,&fs) &&
        fs.f_type==0x01021994 && !flock(fd,LOCK_EX|LOCK_NB)) return fd;
    if (fd>=0) close(fd);
    return -1;
}
static bool visible(const struct slot *s,bool active)
{
    int fd=open(HEALTH,FLAGS);
    struct statvfs v;
    unsigned mask=ST_RDONLY | (active ? ST_NODEV|ST_NOSUID : 0);
    if (fd<0) return false;
    bool ok=mount_id(fd)==(active ? s->trial_id:s->root_id) &&
        same(fd,active ? s->src:s->base) && !fstatvfs(fd,&v) &&
        (v.f_flag&(mask|ST_NOEXEC))==mask &&
        (active ? binary(fd,trial,sizeof(trial)) : binary(fd,ref,sizeof(ref)));
    close(fd);
    return ok;
}
static bool restored(const struct slot *s)
{
    return visible(s,false) && private_root(s->root_id);
}
/* Removal affects only our one private file mount. Never force or detach.
 * Keep trying when a sampler still has the executable mapped. */
static bool retire(const struct slot *s)
{
    if (restored(s)) return true;
    int64_t until=now()+35000;
    do {
        int a=lock(s,SAMPLE), b=a>=0 ? lock(s,RAID) : -1;
        /* Remove only our mount, even if its backing file was damaged. */
        int fd=b>=0 ? open(HEALTH,O_PATH|FLAGS) : -1;
        bool ours=fd>=0 && mount_id(fd)==s->trial_id && same(fd,s->src);
        if (fd>=0) close(fd);
        bool gone=ours && !umount2(HEALTH,UMOUNT_NOFOLLOW);
        int e=errno;
        if (b>=0) close(b);
        if (a>=0) close(a);
        if (gone) return restored(s);
        if (b>=0 && (!ours || (e!=EBUSY && e!=EINTR))) return false;
        usleep(100000);
    } while (remaining(until));
    return false;
}
static bool message(const char *s)
{
    return write(STDOUT_FILENO,s,strlen(s))==(ssize_t)strlen(s);
}
static bool command(int owner,int monitor,int64_t end,char expected)
{
    struct pollfd p[]={{0,POLLIN,0},{owner,POLLIN,0},{monitor,POLLIN,0}};
    char c;
    return !stopped && poll(p,3,remaining(end))==1 && p[0].revents==POLLIN &&
        read(0,&c,1)==1 && c==expected && !stopped && remaining(end);
}
static int worker(struct slot *s,int owner,int monitor,int64_t end)
{
    if (setsid()<0 || !message("READY\n") || !command(owner,monitor,end,'A')) return 1;
    int a=lock(s,SAMPLE), b=a>=0 ? lock(s,RAID) : -1;
    struct stat st;
    struct pollfd p[]={{owner,POLLIN,0},{monitor,POLLIN,0},{0,POLLIN,0}};
    bool ok=b>=0 && lstat(STOPPING,&st)<0 && errno==ENOENT && restored(s) &&
        binary(s->src,trial,sizeof(trial)) && !poll(p,3,0) && !stopped && remaining(end) &&
        !move_mount(s->tree,"",s->base,"",MOVE_MOUNT_F_EMPTY_PATH|MOVE_MOUNT_T_EMPTY_PATH);
    close(s->tree);
    if (ok) ok=visible(s,true);
    if (b>=0) close(b);
    if (a>=0) close(a);
    if (!ok) return 1;
    return message("ARMED\n") && command(owner,monitor,end,'Q') ? 0 : 1;
}
static int watch(pid_t child,int64_t end)
{
    int fd=pidfd_open(child,0), status;
    struct pollfd p={fd,POLLIN,0};
    int n;
    for (;;) {
        if (stopped) { kill(child,SIGTERM); stopped=0; }
        n=fd<0 ? -1 : poll(&p,1,remaining(end));
        if (n>=0 || errno!=EINTR) break;
    }
    if (n!=1) kill(child,SIGKILL);
    while (waitpid(child,&status,0)<0) if (errno!=EINTR) return 1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
int main(int argc,char **argv)
{
    struct stat in;
    if (argc!=2 || !*argv[1] || strspn(argv[1],"0123456789")!=strlen(argv[1]) ||
        strlen(argv[1])>3 || !atoi(argv[1]) || atoi(argv[1])>300 ||
        geteuid() || getppid()<=1 || fstat(0,&in) || !S_ISFIFO(in.st_mode)) return 2;
    int64_t start=now(), end=start+1000*atoi(argv[1]);
    signal(SIGPIPE,SIG_IGN);
    signal(SIGCHLD,SIG_DFL);
    signal(SIGHUP,cancel); signal(SIGINT,cancel); signal(SIGTERM,cancel);
    pid_t parent=getppid();
    if (parent<=1 || start<0 || close_range(3,~0U,0)) return 2;
    int owner=pidfd_open(parent,0), monitor=pidfd_open(getpid(),0);
    struct slot s;
    if (owner<0 || monitor<0 || getppid()!=parent || !prepare(&s)) return 2;
    pid_t child=fork();
    if (child<0) return 2;
    if (!child) {
        int rc=worker(&s,owner,monitor,end);
        if (!retire(&s)) _exit(3);
        if (!rc) _exit(0);
        message("WITHDRAWN\n");
        _exit(1);
    }
    close(s.tree);
    int rc=watch(child,end+40000);
    if (!retire(&s)) { message("RECOVERY-REQUIRED\n"); return 3; }
    message("RESTORED\n");
    return rc;
}
