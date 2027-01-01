/* SPDX-License-Identifier: GPL-3.0-or-later
 * SMART-FINAL-01 from OPT-04 r3. Fixed targets and pins. No call to the sampler or to a device.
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

#define WORK "/run/smart-final"
#define SCHED "/run/revival-storage-maintenance/lock"
#define COUNT (sizeof(items)/sizeof(items[0]))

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
static bool binary(int fd,const unsigned char *data,size_t size,mode_t mode)
{
    struct stat s;
    if (fstat(fd,&s) || s.st_mode!=(S_IFREG|mode) || s.st_uid || s.st_gid ||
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
        for (unsigned i=0;i<COUNT;i++)
            if (!strcmp(point,items[i].path)) { fclose(f); return false; }
        if (n==id)
            ok=!strcmp(root,"/") && !strcmp(point,"/") &&
                !strstr(line," shared:") && strstr(line," - ext4 ");
    }
    ok=ok && !ferror(f);
    fclose(f);
    return ok;
}
struct slot {
    const struct item *pin;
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
    unsigned base=s->root_id;
    for (unsigned i=0;i<COUNT;i++) {
        struct slot *q=s+i;
        q->pin=&items[i];
        q->root_id=base;
        q->ram_id=ram;
        q->base=open(q->pin->path,FLAGS);
        q->src=openat(dir,q->pin->name,FLAGS);
        if (mount_id(q->base)!=q->root_id || mount_id(q->src)!=ram ||
            !binary(q->base,q->pin->ref,q->pin->a,q->pin->mode) || !binary(q->src,q->pin->trial,q->pin->b,q->pin->mode) ||
            fstatvfs(q->src,&v) || v.f_flag&ST_NOEXEC) return false;
        q->tree=open_tree(q->src,"",OPEN_TREE_CLONE|OPEN_TREE_CLOEXEC|AT_EMPTY_PATH);
        struct mount_attr attr={.attr_set=MOUNT_ATTR_RDONLY|MOUNT_ATTR_NOSUID|MOUNT_ATTR_NODEV,
                                .propagation=MS_PRIVATE};
        if (q->tree<0 || mount_setattr(q->tree,"",AT_EMPTY_PATH,&attr,sizeof(attr))) return false;
        q->trial_id=mount_id(q->tree);
        if (!q->trial_id || q->trial_id==ram || q->trial_id==base || !same(q->tree,q->src)) return false;
    }
    return true;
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
    int fd=open(s->pin->path,FLAGS);
    struct statvfs v;
    unsigned mask=ST_RDONLY | (active ? ST_NODEV|ST_NOSUID : 0);
    if (fd<0) return false;
    bool ok=mount_id(fd)==(active ? s->trial_id:s->root_id) &&
        same(fd,active ? s->src:s->base) && !fstatvfs(fd,&v) &&
        (v.f_flag&(mask|ST_NOEXEC))==mask &&
        (active ? binary(fd,s->pin->trial,s->pin->b,s->pin->mode) : binary(fd,s->pin->ref,s->pin->a,s->pin->mode));
    close(fd);
    return ok;
}
static bool restored(const struct slot *s)
{
    for (unsigned i=0;i<COUNT;i++) if (!visible(s+i,false)) return false;
    return private_root(s->root_id);
}
struct locks { int scheduler,sample,raid; };
static bool reserve(const struct slot *s,struct locks *l)
{
    l->scheduler=lock(s,SCHED);
    l->sample=l->scheduler>=0 ? lock(s,SAMPLE) : -1;
    l->raid=l->sample>=0 ? lock(s,RAID) : -1;
    return l->raid>=0;
}
static void release(struct locks *l)
{
    if (l->raid>=0) close(l->raid);
    if (l->sample>=0) close(l->sample);
    if (l->scheduler>=0) close(l->scheduler);
}
/* Roll back even a partial publish after worker loss, in reverse order.
 * Never remove an unrelated overmount, never detach an open mount. */
static bool undo(const struct slot *s)
{
    for (unsigned i=COUNT;i>0;i--) {
        const struct slot *q=s+i-1;
        if (visible(q,false)) continue;
        int fd=open(q->pin->path,O_PATH|FLAGS);
        if (fd<0) return false;
        bool ours=mount_id(fd)==q->trial_id && same(fd,q->src);
        close(fd);
        if (!ours || umount2(q->pin->path,UMOUNT_NOFOLLOW)) return false;
    }
    return restored(s);
}
static bool retire(const struct slot *s)
{
    if (restored(s)) return true;
    int64_t until=now()+35000;
    do {
        struct locks l;
        bool done=reserve(s,&l) && undo(s);
        release(&l);
        if (done) return true;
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
    struct locks l;
    struct stat st;
    struct pollfd p[]={{owner,POLLIN,0},{monitor,POLLIN,0},{0,POLLIN,0}};
    bool ok=reserve(s,&l) && lstat(STOPPING,&st)<0 && errno==ENOENT &&
#ifdef CERTIFY_ONLY
        !lstat("/run/revival-storage-maintenance/stopping",&st) &&
        S_ISREG(st.st_mode) && !st.st_uid && !st.st_size && st.st_nlink==1 &&
#else
        lstat("/run/revival-storage-maintenance/stopping",&st)<0 && errno==ENOENT &&
#endif
        restored(s);
    for (unsigned i=0;i<COUNT;i++) {
        struct slot *q=s+i;
        ok=ok && binary(q->src,q->pin->trial,q->pin->b,q->pin->mode) &&
            !poll(p,3,0) && !stopped && remaining(end) &&
            !move_mount(q->tree,"",q->base,"",MOVE_MOUNT_F_EMPTY_PATH|MOVE_MOUNT_T_EMPTY_PATH) &&
            visible(q,true);
        close(q->tree);
    }
    if (!ok && l.raid>=0) (void)undo(s);
    release(&l);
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
    struct slot s[COUNT]={0};
    if (owner<0 || monitor<0 || getppid()!=parent || !prepare(s)) return 2;
    pid_t child=fork();
    if (child<0) return 2;
    if (!child) {
        int rc=worker(s,owner,monitor,end);
        if (!retire(s)) _exit(3);
        if (!rc) _exit(0);
        message("WITHDRAWN\n");
        _exit(1);
    }
    for (unsigned i=0;i<COUNT;i++) close(s[i].tree);
    int rc=watch(child,end+40000);
    if (!retire(s)) { message("RECOVERY-REQUIRED\n"); return 3; }
    message("RESTORED\n");
    return rc;
}
