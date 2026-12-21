/* Host-only. Real mkdir/open, chmod, fsync, rename and xattr I/O in a disposable
 * directory. Mountinfo, identities, namespace and trusted.* are stand-ins.
 * No mounts, root privileges or production paths are needed. */
#define _GNU_SOURCE
#include <assert.h>
#include <dirent.h>
#include <stdio.h>
#include <sys/random.h>
#include <sys/sysmacros.h>
#include <sys/xattr.h>
#include "publication.h"
#include "share-policy.h"

#define TEST_XATTR "user.revival.private"
#define TEST_STAGE "user.revival.private-stage"
#define TOKEN "00112233445566778899aabbccddeeff"
#define STAGE VOLUME "/.stage-" TOKEN
static char mounts[2048];
static bool initial = true, acl, seal_failure, stage_failure, collision, cleanup_failure;
static unsigned sync_failure;
static gid_t assigned;
static ino_t root_ino, area_ino;

static int test_open(const char *path, int flags)
{
    assert(!strcmp(path, "/"));
    return open(".", flags);
}

static FILE *test_fopen(const char *path, const char *mode)
{
    assert(!strcmp(path, "/proc/self/mountinfo") && !strcmp(mode, "re"));
    return fmemopen(mounts, strlen(mounts), "r");
}

static int test_fstat(int fd, struct stat *info)
{
    if (fstat(fd, info))
        return -1;
    info->st_uid = 0;
    info->st_gid = info->st_ino == area_ino ? assigned : 0;
    if (info->st_ino == root_ino)
        info->st_ino = 2;
    info->st_dev = makedev(8, 77);
    return 0;
}

static int test_fstatat(int fd, const char *path, struct stat *info, int flags)
{
    if (fstatat(fd, path, info, flags))
        return -1;
    info->st_dev = makedev(8, 77);
    return 0;
}

static int test_unlinkat(int fd, const char *path, int flags)
{
    assert(flags == AT_REMOVEDIR);
    int rc = cleanup_failure ? -1 : unlinkat(fd, path, flags);
    if (!rc && !strcmp(path, "area"))
        area_ino = 0; /* The host may immediately reuse this synthetic GID's inode. */
    return rc;
}

static int test_fchown(int fd, uid_t uid, gid_t gid)
{
    struct stat info;
    assert(uid == 0 && !fstat(fd, &info));
    assigned = gid;
    area_ino = info.st_ino;
    return 0;
}

static int test_fsync(int fd)
{
    return sync_failure && !--sync_failure ? -1 : fsync(fd);
}

static ssize_t test_fgetxattr(int fd, const char *key, void *value, size_t size)
{
    if (!strcmp(key, "trusted.revival.private"))
        return fgetxattr(fd, TEST_XATTR, value, size);
    if (!strcmp(key, "trusted.revival.private-stage"))
        return fgetxattr(fd, TEST_STAGE, value, size);
    assert(!strcmp(key, "system.posix_acl_default") || !strcmp(key, "system.posix_acl_access"));
    if (acl && !strcmp(key, "system.posix_acl_default"))
        return 12;
    errno = ENODATA;
    return -1;
}

static int test_fsetxattr(int fd, const char *key, const void *value, size_t size, int flags)
{
    assert(size == 32 && flags == XATTR_CREATE);
    if (!strcmp(key, "trusted.revival.private-stage"))
        return stage_failure ? -1 : fsetxattr(fd, TEST_STAGE, value, size, flags);
    assert(!strcmp(key, "trusted.revival.private"));
    return seal_failure ? -1 : fsetxattr(fd, TEST_XATTR, value, size, flags);
}

static int test_renameat2(int source, const char *child, int root, const char *name, unsigned flags)
{
    assert(flags == RENAME_NOREPLACE);
    if (collision)
        assert(!mkdirat(root, name, 0750));
    return renameat2(source, child, root, name, flags);
}

#define renameat2 test_renameat2
#define initial_mount_namespace() (initial)
#define open test_open
#define fopen test_fopen
#define fstat test_fstat
#define fstatat test_fstatat
#define unlinkat test_unlinkat
#define fchown test_fchown
#define fsync test_fsync
#define fgetxattr test_fgetxattr
#define fsetxattr test_fsetxattr
#include "private-volume.h"
#undef renameat2
#undef initial_mount_namespace
#undef open
#undef fopen
#undef fstat
#undef fstatat
#undef unlinkat
#undef fchown
#undef fsync
#undef fgetxattr
#undef fsetxattr

#define VOLUME "srv/revival/private"
#define AREA VOLUME "/g3101"
#define FLAGS "nosuid,nodev,noexec"
#define LINE "55 1 8:77 / " PRIVATE_ROOT " rw," FLAGS " - ext4 /dev/mock rw\n"

static void topology(void)
{
    assert(!private_volume_ready());
    const char *invalid[] = {
        "55 1 8:78 / " PRIVATE_ROOT " rw," FLAGS " - ext4 /dev/mock rw\n",
        "55 1 8:77 /sub " PRIVATE_ROOT " rw," FLAGS " - ext4 /dev/mock rw\n",
        "55 1 8:77 / " PRIVATE_ROOT " rw," FLAGS " - tmpfs mock rw\n",
        "55 1 8:77 / " PRIVATE_ROOT " rw,nodev,noexec - ext4 /dev/mock rw\n",
        "55 1 8:77 / " PRIVATE_ROOT " rw,nosuid,noexec - ext4 /dev/mock rw\n",
        "55 1 8:77 / " PRIVATE_ROOT " rw,nodev,nosuid - ext4 /dev/mock rw\n",
        "55 1 8:77 / " PRIVATE_ROOT " ro,rw," FLAGS " - ext4 /dev/mock rw\n",
        LINE LINE,
        LINE "58 55 0:44 / " PRIVATE_ROOT "/g3101/inside rw - tmpfs tmpfs rw\n",
        LINE "58 55 8:77 /g3101 /elsewhere rw - ext4 /dev/mock rw\n",
        "58 55 8:77 / /alias rw - ext4 /dev/mock rw\n" LINE,
        LINE "incomplete\n",
    };
    for (size_t i = 0; i < sizeof(invalid)/sizeof(*invalid); ++i) {
        strcpy(mounts, invalid[i]);
        assert(!private_volume_available(false));
    }
    strcpy(mounts, LINE "58 1 8:78 / " PRIVATE_ROOT "2 rw - ext4 /dev/other rw\n");
    assert(private_volume_ready());
    strcpy(mounts, "55 1 8:77 / " PRIVATE_ROOT " rw," FLAGS " shared:9 master:1 - ext4 /dev/mock rw\n");
    assert(private_volume_ready());
    initial = false;
    assert(!private_volume_ready());
    initial = true;
    acl = true;
    assert(!private_volume_ready());
    acl = false;
    assert(!chmod("srv", 0775) && !private_volume_ready() && !chmod("srv", 0755));
    assert(!chmod(VOLUME, 0755) && !private_volume_ready() && !chmod(VOLUME, 0711));
    assert(private_volume_ready());
}

static void areas(void)
{
    const char token[] = TOKEN;
    const char again[] = "10112233445566778899aabbccddeeff";
    assert(private_area_absent(3101, token));
    assert(!private_area_absent(3099, token) && !private_area_absent(3101, NULL));
    assert(!private_area_absent(3101, "bad"));
    sync_failure = 1;
    assert(!private_area_absent(3101, token) && private_area_absent(3101, token));
    assert(!private_area_create(3101, NULL) && !private_area_create(3101, "bad"));
    assert(!private_area_create(3101, "00112233445566778899aabbccddeefF"));
    assert(!private_area_create(3099, token) && !private_area_create(3356, token));
    assert(!private_area_valid(3101, NULL) && !private_area_valid(3101, "invalid"));
    assert(private_gid_ok(3100) && private_gid_ok(3355));
    assert(!symlink(".", AREA) && !private_area_absent(3101, token));
    assert(!private_area_create(3101, token) && !unlink(AREA));
    assert(private_area_create(3101, token));
    assert(strlen(token) == 32 && private_area_valid(3101, token));
    assert(private_area_create(3101, token));
    assert(!private_area_create(3101, again) && private_area_valid(3101, token));
    assert(!private_area_valid(3101, again));
    assert(!rename(AREA, VOLUME "/saved") && !symlink("saved", AREA));
    assert(!private_area_valid(3101, token));
    assert(!unlink(AREA) && !rename(VOLUME "/saved", AREA));
    assigned++;
    assert(!private_area_valid(3101, token));
    assigned--;
    assert(!chmod(AREA, 0770) && !private_area_valid(3101, token));
    assert(!private_area_create(3101, token));
    assert(!chmod(AREA, 02770) && private_area_valid(3101, token));
    strcpy(mounts, "55 1 8:77 / " PRIVATE_ROOT " ro," FLAGS " - ext4 /dev/mock ro\n");
    assert(!private_volume_ready() && private_area_valid(3101, token));
    assert(!private_area_create(3102, again) && !private_area_absent(3102, again));
    strcpy(mounts, LINE);
    assert(!setxattr(AREA, TEST_XATTR, token, sizeof(token), XATTR_REPLACE));
    assert(!private_area_valid(3101, token));
    assert(!removexattr(AREA, TEST_XATTR) && !private_area_valid(3101, token));
    assert(!private_area_create(3101, again) && !rmdir(AREA));
    area_ino = 0;
    assert(!symlink(".", STAGE) && !private_area_absent(3101, token));
    assert(!private_area_create(3101, token) && !unlink(STAGE));
    assert(!mkdir(STAGE, 0700) && !private_area_absent(3101, token));
    assert(!private_area_create(3101, token));
    assert(!setxattr(STAGE, TEST_STAGE, again, 32, XATTR_CREATE));
    assert(!private_area_create(3101, token) && !rmdir(STAGE));
    stage_failure = true;
    for (unsigned i = 0; i < 5; i++)
        assert(!private_area_create(3101, token) && private_area_absent(3101, token));
    stage_failure = false;
    for (unsigned failure = 0; failure <= 6; failure++) {
        struct stat info, after;
        seal_failure = failure == 0;
        collision = failure == 6;
        sync_failure = collision ? 0 : failure;
        assigned = 0;
        area_ino = 0;
        assert(!private_area_create(3101, token));
        seal_failure = false;
        if (collision) {
            assert(!lstat(AREA, &info) && info.st_mode == (S_IFDIR | 0750));
            assert(!private_area_create(3101, token));
            assert(!lstat(AREA, &after) && info.st_ino == after.st_ino && info.st_mode == after.st_mode);
            assert(getxattr(AREA, TEST_XATTR, NULL, 0) < 0 && errno == ENODATA);
            assert(!rmdir(AREA));
            collision = false;
        } else if (failure < 3) {
            assert(lstat(AREA, &info) && errno == ENOENT && private_area_absent(3101, token));
        } else {
            assert(!lstat(AREA, &info) && private_area_valid(3101, token));
            assert(!private_area_create(3101, again));
        }
        assert(private_area_create(3101, token) && private_area_valid(3101, token));
        if (failure >= 3 && failure <= 5)
            assert(!lstat(AREA, &after) && info.st_ino == after.st_ino);
        assert(!rmdir(AREA));
        assert(private_area_absent(3101, token));
    }
    /* Leave a fully sealed pre-rename tree as on an abrupt stop, then
     * enforce identity and retry without allocating a second child. */
    area_ino = 0;
    sync_failure = 1;
    cleanup_failure = true;
    assert(!private_area_create(3101, token) && !private_area_absent(3101, token));
    cleanup_failure = false;
    struct stat saved, published;
    assert(!lstat(STAGE "/area", &saved));
    assert(!setxattr(STAGE "/area", TEST_XATTR, again, 32, XATTR_REPLACE));
    assert(!private_area_create(3101, token) && !private_area_absent(3101, token));
    assert(!setxattr(STAGE "/area", TEST_XATTR, token, 32, XATTR_REPLACE));
    assert(private_area_create(3101, token) && !private_area_absent(3101, token));
    assert(!lstat(AREA, &published) && saved.st_ino == published.st_ino);
    assert(lstat(STAGE, &saved) && errno == ENOENT);
    assert(!rmdir(AREA) && private_area_absent(3101, token));
}

int main(void)
{
    struct stat info;
    umask(0);
    assert(!mkdir("srv", 0755) && !mkdir("srv/revival", 0755) && !mkdir(VOLUME, 0711));
    assert(!stat(VOLUME, &info));
    root_ino = info.st_ino;
    topology();
    areas();
    assert(!rmdir(VOLUME) && !rmdir("srv/revival") && !rmdir("srv"));
    puts("PASS private volume topology, RO/RW, sealed identities and failure closure");
}
