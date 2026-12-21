// SPDX-License-Identifier: GPL-3.0-or-later
// Private guest only. A second mount represents another view of the same inode.
#define _GNU_SOURCE
#include <endian.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/posix_acl.h>
#include <linux/posix_acl_xattr.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/xattr.h>
#include <unistd.h>

#define CHECK(test) do { if (!(test)) { fprintf(stderr, "fixture line %d errno %d\n", __LINE__, errno); _exit(80); } } while (0)
enum { SERVICE = 5201, LAB = 5202, GROUP = 5301, EXTRA = 5302 };
static const struct actor { const char *role; uid_t uid; int extra; } actors[] = {
    {"common", SERVICE, 0}, {"common_plus", SERVICE, 1}, {"lab", LAB, 1}
};
static const char *paths[] = { "parent/leaf/data", "view/data" };
static const char *access_acl = "system.posix_acl_access";
static const char *default_acl = "system.posix_acl_default";

static void acl(const char *file, const char *name, uid_t named, unsigned mask) {
    struct {
        struct posix_acl_xattr_header h;
        struct posix_acl_xattr_entry e[5];
    } value = { {htole32(POSIX_ACL_XATTR_VERSION)}, {{0}} }, back;
    const unsigned tags[] = {ACL_USER_OBJ,ACL_USER,ACL_GROUP_OBJ,ACL_MASK,ACL_OTHER};
    const unsigned rights[] = {6,6,0,mask,0};
    for (int i=0;i<5;i++) {
        value.e[i].e_tag = htole16(tags[i]);
        value.e[i].e_perm = htole16(rights[i]);
        value.e[i].e_id = htole32(i==1 ? named : (unsigned)-1);
    }
    CHECK(setxattr(file,name,&value,sizeof(value),0)==0);
    CHECK(getxattr(file,name,&back,sizeof(back))==(ssize_t)sizeof(value));
    CHECK(!memcmp(&value,&back,sizeof(value)));
}
static void same(void) {
    struct stat one,two;
    CHECK(stat(paths[0],&one)==0 && stat(paths[1],&two)==0);
    CHECK(one.st_ino==two.st_ino && one.st_dev==two.st_dev);
}
static void become(int i) {
    gid_t group=EXTRA, got=0;
    CHECK(setgroups(actors[i].extra, &group)==0);
    CHECK(setgid(GROUP)==0 && setuid(actors[i].uid)==0);
    CHECK(geteuid()==actors[i].uid && getegid()==GROUP);
    CHECK(getgroups(1,&got)==actors[i].extra && (!actors[i].extra || got==EXTRA));
}
static int access_bit(const char *path,int flags) {
    int fd=open(path,flags|O_NOFOLLOW);
    if (fd<0) { CHECK(errno==EACCES); return 0; }
    char c='x';
    if (flags==O_RDONLY) CHECK(read(fd,&c,1)==1 && c=='x');
    else CHECK(write(fd,&c,1)==1);
    CHECK(close(fd)==0);
    return 1;
}
static void collect(pid_t pid, int expected) {
    int code;
    CHECK(pid>0 && waitpid(pid,&code,0)==pid && WIFEXITED(code) && WEXITSTATUS(code)==expected);
}
static void verify(const char *label,int x,int y,int z) {
    int expected[]={x,y,z};
    same();
    for (int i=0;i<3;i++) for (int view=0;view<2;view++) {
        pid_t pid=fork();
        if (!pid) {
            become(i);
            int r=access_bit(paths[view],O_RDONLY), w=access_bit(paths[view],O_WRONLY);
            _exit(r+2*w);
        }
        collect(pid,expected[i]);
        printf("ACL %s %s %s %d %d\n",label,actors[i].role,
               view?"child":"parent",expected[i]&1,expected[i]>>1);
    }
}
static void create(mode_t mode) {
    int fd=open(paths[0],O_CREAT|O_EXCL|O_WRONLY,mode);
    CHECK(fd>=0 && write(fd,"x",1)==1 && close(fd)==0);
}
static void locks(void) {
    // Drop privileges before acquiring a one-byte POSIX record lock.
    int ready[2],release[2];
    CHECK(pipe(ready)==0 && pipe(release)==0);
    struct flock l={.l_type=F_WRLCK,.l_whence=SEEK_SET,.l_start=0,.l_len=1};
    pid_t holder=fork();
    CHECK(holder>=0);
    if (!holder) {
        char c;
        close(ready[0]); close(release[1]);
        become(0);
        int fd=open(paths[0],O_RDWR);
        CHECK(fd>=0 && fcntl(fd,F_SETLK,&l)==0);
        CHECK(write(ready[1],"r",1)==1 && read(release[0],&c,1)==1 && close(fd)==0);
        _exit(0);
    }
    close(ready[1]); close(release[0]);
    char c;
    CHECK(read(ready[0],&c,1)==1 && c=='r');
    for (int held=1;held>=0;held--) {
        for (int i=1;i<=2;i++) {
            pid_t contender=fork();
            if (!contender) {
                become(i);
                int fd=open(paths[1],O_RDWR);
                CHECK(fd>=0);
                int rc=fcntl(fd,F_SETLK,&l);
                if (held) CHECK(rc==-1 && (errno==EACCES || errno==EAGAIN));
                else CHECK(rc==0);
                CHECK(close(fd)==0);
                _exit(0);
            }
            collect(contender,0);
            printf("ACL_LOCK %s %s\n",actors[i].role,held?"conflict":"acquired");
        }
        if (held) { CHECK(write(release[1],"x",1)==1); collect(holder,0); }
    }
    close(ready[0]); close(release[1]);
}
int main(int argc,char **argv) {
    if (argc!=2 || strcmp(argv[1],"--guest-initramfs") || getppid()!=1 || geteuid()!=0) return 2;
    umask(0);
    CHECK(mount("tmpfs","/fixture","tmpfs",MS_NOSUID|MS_NODEV|MS_NOEXEC,"size=1m,mode=0755")==0);
    CHECK(chdir("/fixture")==0 && mkdir("parent",0755)==0 && mkdir("parent/leaf",0755)==0);
    CHECK(mkdir("view",0755)==0 && mount("parent/leaf","view",NULL,MS_BIND,NULL)==0);
    create(0600);
    verify("base",0,0,0);
    acl(paths[0],access_acl,SERVICE,6);
    verify("service",3,3,0);
    acl(paths[0],access_acl,SERVICE,4);
    verify("mask",1,1,0);
    acl(paths[0],access_acl,LAB,4);
    verify("distinct",0,0,1);
    acl("view",default_acl,SERVICE,6);
    verify("unchanged",0,0,1);
    CHECK(unlink(paths[0])==0);
    create(0640);
    verify("inherited",1,1,0);
    CHECK(unlink(paths[0])==0 && removexattr("view",default_acl)==0);
    create(0660);
    CHECK(chown(paths[0],0,GROUP)==0);
    verify("group",3,3,3);
    locks();
    CHECK(unlink(paths[0])==0 && umount("view")==0 && rmdir("view")==0);
    CHECK(rmdir("parent/leaf")==0 && rmdir("parent")==0 && chdir("/")==0);
    CHECK(umount("/fixture")==0);
    puts("ACL_CLEAN");
    return 0;
}
