/* Host-only. Real file descriptors, mkdir, renameat2, inode and xattr I/O.
 * Emulate ext4, identities, immutable ioctl and mountinfo in a temporary
 * directory. No mounts, block devices or elevated privileges. */
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/vfs.h>
#include <sys/xattr.h>
#include <unistd.h>

#define DATA "/srv/revival/data"
#define ANCHOR ".revival:private"
#define SEAL "user.revival.private-md"

static char topology[2048];
static ino_t root, anchor;
static gid_t assigned;
static bool immutable, fail_set, moved, unsupported, replaced;
static int claims;

static int test_stat(int fd, struct stat *st)
{
    if (fstat(fd, st))
        return -1;
    st->st_uid = 0;
    st->st_gid = st->st_ino == anchor ? assigned : 0;
    if (st->st_ino == root)
        st->st_ino = 2;
    return 0;
}

static int test_fs(int fd, struct statfs *status)
{
    if (fstatfs(fd, status))
        return -1;
    status->f_type = unsupported ? 0x01021994 : 0xef53;
    return 0;
}

static int test_owner(int fd, uid_t uid, gid_t gid)
{
    struct stat status;
    assert(!uid && gid == 457 && !fstat(fd, &status));
    claims++;
    anchor = status.st_ino;
    assigned = gid;
    return 0;
}

static int test_flags(int fd, unsigned long op, int *flags)
{
    struct stat status;
    assert(!fstat(fd, &status) && status.st_ino == anchor);
    if (op == FS_IOC_GETFLAGS) {
        *flags = FS_EXTENT_FL | (immutable ? FS_IMMUTABLE_FL : 0);
        return 0;
    }
    assert(op == FS_IOC_SETFLAGS && *flags == (FS_EXTENT_FL | FS_IMMUTABLE_FL));
    if (fail_set)
        return -1;
    if (moved) {
        assert(!rename(ANCHOR, "moved") && !mkdir(ANCHOR, 0700));
        replaced = true;
    }
    immutable = true;
    return 0;
}

static FILE *test_file(const char *path, const char *mode)
{
    if (!strcmp(path, "/proc/self/mountinfo"))
        return fmemopen(topology, strlen(topology), "r");
    return fopen(path, mode);
}

static const char *test_key(const char *name)
{
    return !strcmp(name, "trusted.revival.private-md") ? SEAL : name;
}

#define fstat test_stat
#define fstatfs test_fs
#define fchown test_owner
#define ioctl test_flags
#define fopen test_file
#define fgetxattr(fd,key,value,len) fgetxattr((fd),test_key(key),(value),(len))
#define fsetxattr(fd,key,value,len,flags) fsetxattr((fd),test_key(key),(value),(len),(flags))
#include "private-md.h"
#undef fstat
#undef fstatfs
#undef fchown
#undef ioctl
#undef fopen
#undef fgetxattr
#undef fsetxattr

static void layout(int fd, const char *flags, const char *super, const char *extra)
{
    struct stat st;
    assert(!fstat(fd, &st));
    char dev[32];
    snprintf(dev, sizeof(dev), "%u:%u", major(st.st_dev), minor(st.st_dev));
    int n = snprintf(topology, sizeof(topology),
        "%llu 1 %s / " DATA " %s shared:5 - ext4 /dev/mock %s\n",
        private_md_mount_id(fd), dev, flags, super);
    assert(n > 0 && n < (int)sizeof(topology));
    if (extra)
        snprintf(topology+n, sizeof(topology)-n, "70 1 %s %s rw - ext4 /dev/mock rw\n", dev, extra);
}

static void rejected(int data)
{
    layout(data, "rw", "rw", NULL);
    assert(private_md_missing(data) && private_md_open(data, false) < 0);
    assert(!mkdir(ANCHOR, 0700));
    assert(!private_md_missing(data) && private_md_open(data, true) < 0);
    assert(!claims && !rmdir(ANCHOR));
    assert(!symlink(".", ANCHOR));
    assert(!private_md_missing(data) && private_md_open(data, true) < 0);
    assert(!claims && !unlink(ANCHOR));
    unsupported = true;
    assert(!private_md_missing(data) && private_md_open(data, true) < 0);
    unsupported = false;
    assert(!fchmod(data, 0700) && private_md_open(data, true) < 0);
    assert(!fchmod(data, 0701) && private_md_open(data, true) < 0);
    assert(!fchmod(data, 02755) && private_md_open(data, true) < 0);
    assert(!fchmod(data, 0755));
    layout(data, "rw", "rw,grpid", NULL);
    assert(private_md_open(data, true) < 0 && !claims);
    layout(data, "rw", "rw,bsdgroups,other", NULL);
    assert(private_md_open(data, true) < 0 && !claims);
    const char *bad[] = {"/ /alias", "/" ANCHOR " /other",
        "/" ANCHOR "/areas/g3101 /alias", "/open " DATA "/" ANCHOR "/nested"};
    for (size_t i = 0; i < sizeof(bad)/sizeof(*bad); ++i) {
        layout(data, "rw", "rw", bad[i]);
        assert(private_md_open(data, true) < 0 && !claims);
    }
    layout(data, "ro", "ro,noload", NULL);
    assert(private_md_open(data, true) < 0 && !claims);
    layout(data, "rw", "ro", NULL);
    assert(private_md_open(data, true) < 0 && !claims);
}

static void accepted(int data)
{
    layout(data, "rw", "rw,noatime", "/downloads /run/other");
    int areas = private_md_open(data, true);
    assert(areas >= 0 && immutable && claims == 1 && assigned == PRIVATE_MD_GID);
    assert(!private_md_missing(data) && private_md_view_ok(data, areas, true));
    assert(!private_md_view_ok(data, data, true));
    assert(!mkdirat(areas, "sample", 0700));
    int again = private_md_open(data, true);
    assert(again >= 0 && claims == 1 && !unlinkat(again, "sample", AT_REMOVEDIR));
    close(again);
    layout(data, "ro", "ro,noload", NULL);
    assert(private_md_view_ok(data, areas, false) && !private_md_view_ok(data, areas, true));
    layout(data, "rw", "rw", "/" ANCHOR "/areas /alias");
    assert(!private_md_view_ok(data, areas, false));
    layout(data, "rw", "rw", NULL);
    immutable = false;
    assert(private_md_open(data, true) < 0 && claims == 1);
    immutable = true;
    assigned++;
    assert(!private_md_view_ok(data, areas, false));
    assigned--;
    assert(!fchmod(areas, 0755) && !private_md_view_ok(data, areas, false));
    assert(!fchmod(areas, 0711) && private_md_view_ok(data, areas, true));
    assert(!fsetxattr(areas, SEAL, "x", 1, XATTR_REPLACE));
    assert(!private_md_view_ok(data, areas, false));
    close(areas);
}

static void reset(void)
{
    assert(!rmdir(ANCHOR "/areas") && !rmdir(ANCHOR));
    immutable = false;
    anchor = 0;
    claims = 0;
}

int main(void)
{
    umask(0077);
    int data = open(".", O_RDONLY | O_DIRECTORY);
    struct stat status;
    assert(data >= 0 && !fstat(data, &status));
    root = status.st_ino;
    rejected(data);
    accepted(data);
    reset();
    fail_set = true;
    assert(private_md_open(data, true) < 0 && !immutable);
    fail_set = false;
    assert(private_md_open(data, true) < 0 && claims == 1);
    assert(!mkdir(ANCHOR "/areas/extra", 0700));
    assert(!private_md_reconcile(data) && !immutable && !rmdir(ANCHOR "/areas/extra"));
    assert(!mkdir(ANCHOR "/extra", 0700));
    assert(!private_md_reconcile(data) && !immutable && !rmdir(ANCHOR "/extra"));
    layout(data, "ro", "ro", NULL);
    assert(!private_md_reconcile(data) && !immutable);
    layout(data, "rw", "rw", NULL);
    assert(private_md_reconcile(data) && immutable && !private_md_reconcile(data));
    reset();
    moved = true;
    assert(private_md_open(data, true) < 0 && replaced);
    assert(!rmdir(ANCHOR) && !rename("moved", ANCHOR));
    reset();
    close(data);
    puts("PASS same-volume topology, exclusive provisioning, ownership, RO/RW, substitution and failure closure");
}
