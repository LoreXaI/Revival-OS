#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "media-move.h"
#include "file-operations.h"
#include "../../../apps/amule/completed-file.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <sys/ioctl.h>
#include <sys/file.h>
#include <sys/syscall.h>
#include <unistd.h>

#define AMULE_ID 454
#define MEDIA_ID 455
#define DIR_FLAGS (O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
#define FILE_FLAGS (O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)

static int fail(int error)
{
    errno = error;
    return -1;
}

static int rename_new(int source, const char *name, int dest)
{
    return syscall(SYS_renameat2, source, name, dest, name, RENAME_NOREPLACE);
}

static int private_directory(int parent, const char *name, bool create)
{
    if (create) {
        /* The web broker's file-oriented umask also masks owner search. */
        mode_t previous_mask = umask(0077);
        int created = mkdirat(parent, name, 0700);
        int error = errno;
        umask(previous_mask);
        if (created) {
            if (error != EEXIST)
                return fail(error);
        } else {
            int writable_parent = openat(parent, ".", DIR_FLAGS);
            if (writable_parent < 0)
                return -1;
            int synced = fsync(writable_parent);
            int error = errno;
            close(writable_parent);
            if (synced)
                return fail(error);
        }
    }
    int path = revival_files_open_directory(parent, name);
    if (path < 0)
        return -1;
    int fd = openat(path, ".", DIR_FLAGS);
    int error = errno;
    close(path);
    if (fd < 0)
        return fail(error);
    struct stat status;
    if (fstat(fd, &status) || status.st_uid != 0 || status.st_gid != 0 ||
        (status.st_mode != (S_IFDIR | 0700) && status.st_mode != (S_IFDIR | 0600))) {
        close(fd);
        return fail(EPERM);
    }
    /* Affected releases left this exact root-only mode on the private stage.
     * Permit its use in read/recovery paths and restore search on the next move. */
    if (create && status.st_mode == (S_IFDIR | 0600) && (fchmod(fd, 0700) || fsync(fd))) {
        error = errno;
        close(fd);
        return fail(error);
    }
    return fd;
}

int media_stage_open(int branch, int incoming, bool create)
{
    struct stat directory;
    struct stat parent_status;
    if (fstat(incoming, &directory) || fstat(branch, &parent_status))
        return -1;
    if (parent_status.st_mode != (S_IFDIR | 0711) || parent_status.st_uid != 0 ||
        parent_status.st_gid != 0 || parent_status.st_dev != directory.st_dev)
        return fail(EPERM);
    int parent = private_directory(branch, ".revival-media-transfer", create);
    if (parent < 0)
        return -1;
    uint32_t generation = 0;
    if (ioctl(incoming, FS_IOC_GETVERSION, &generation)) {
        int error = errno;
        close(parent);
        return fail(error);
    }
    char key[48];
    snprintf(key, sizeof(key), "%" PRIuMAX "-%" PRIu32, (uintmax_t)directory.st_ino, generation);
    int fd = private_directory(parent, key, create);
    int error = errno;
    close(parent);
    if (fd < 0)
        return fail(error);
    if (flock(fd, LOCK_EX | LOCK_NB)) {
        error = errno;
        close(fd);
        return fail(error);
    }
    return fd;
}

static bool no_acl(int fd, const char *attribute)
{
    if (fgetxattr(fd, attribute, NULL, 0) >= 0)
        return false;
    return errno == ENODATA || errno == EOPNOTSUPP;
}

static int open_regular(int directory, const char *name)
{
    if (!completed_name(name))
        return fail(EINVAL);
    int path = openat(directory, name, O_PATH | O_NOFOLLOW | O_CLOEXEC);
    if (path < 0)
        return -1;
    struct stat st;
    if (fstat(path, &st) || !S_ISREG(st.st_mode) || st.st_nlink != 1) {
        close(path);
        return fail(EINVAL);
    }
    /* Always open the pinned regular inode, including while the file is in
     * the private stage. This privileged path never opens devices or FIFOs. */
    char proc[40];
    snprintf(proc, sizeof(proc), "/proc/self/fd/%d", path);
    int fd = open(proc, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    int error = errno;
    close(path);
    return fd < 0 ? fail(error) : fd;
}

static bool received(int fd, const char *name, struct stat *st)
{
    return !fstat(fd, st) && completed_marked(fd, name, st) &&
           no_acl(fd, "system.posix_acl_access");
}

bool media_file_ready(int incoming, const char *name)
{
    if (!completed_name(name))
        return false;
    /* Also used by the unprivileged listing child, whose jail has no /proc. */
    struct stat st;
    if (fstatat(incoming, name, &st, AT_SYMLINK_NOFOLLOW) ||
        st.st_mode != (S_IFREG | 0600) || st.st_uid != AMULE_ID || st.st_gid != AMULE_ID)
        return false;
    int fd = openat(incoming, name, FILE_FLAGS);
    if (fd < 0)
        return false;
    bool valid = received(fd, name, &st) && st.st_mode == (S_IFREG | 0600) &&
                 st.st_uid == AMULE_ID && st.st_gid == AMULE_ID;
    close(fd);
    return valid;
}

/* Return a capture that never reached its destination. Name conflicts keep
 * both inodes intact. Only the exact receipt and our own intermediate
 * ownership/mode authorize reversing metadata in the root-private stage. */
static int restore(int stage, int incoming, const char *name, uid_t share_uid)
{
    int fd = open_regular(stage, name);
    if (fd >= 0) {
        struct stat st;
        if (received(fd, name, &st) && st.st_uid == share_uid && st.st_gid == MEDIA_ID &&
            (st.st_mode == (S_IFREG | 0640) || st.st_mode == (S_IFREG | 0600))) {
            if (fchmod(fd, 0600) || fchown(fd, AMULE_ID, AMULE_ID) || fsync(fd)) {
                int error = errno;
                close(fd);
                return fail(error);
            }
        }
        close(fd);
    }
    if (rename_new(stage, name, incoming) || fsync(incoming) || fsync(stage))
        return -1;
    return 0;
}

int media_stage_recover(int stage, int incoming, uid_t share_uid)
{
    /* A request first drains previous interrupted work. At most one new
     * capture exists per serialized request. Reopen for a fresh dir offset. */
    int fd = openat(stage, ".", DIR_FLAGS);
    if (fd < 0)
        return -1;
    DIR *dir = fdopendir(fd);
    if (!dir) {
        close(fd);
        return -1;
    }
    int error = 0;
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(dir);
        if (!entry) {
            error = errno;
            break;
        }
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, ".."))
            continue;
        if (!completed_name(entry->d_name) || restore(stage, incoming, entry->d_name, share_uid)) {
            error = errno ? errno : ESTALE;
            break;
        }
    }
    closedir(dir);
    return error ? fail(error) : 0;
}

static bool still_at(int parent, const char *name, int expected)
{
    int fd = revival_files_open_directory(parent, name);
    if (fd < 0)
        return false;
    struct stat wanted, current;
    bool same = !fstat(expected, &wanted) && !fstat(fd, &current) &&
                current.st_dev == wanted.st_dev && current.st_ino == wanted.st_ino;
    close(fd);
    return same;
}

int media_file_move(int stage, int incoming, int destination, int volume, int branch,
                    const char *incoming_name, const char *dest_path, const char *name,
                    uid_t share_uid, bool *committed)
{
    *committed = false;
    if (!share_uid || share_uid == AMULE_ID || share_uid == MEDIA_ID ||
        !no_acl(destination, "system.posix_acl_default"))
        return fail(EPERM);
    int fd = open_regular(incoming, name);
    struct stat expected, captured;
    if (fd < 0 || !received(fd, name, &expected) || expected.st_mode != (S_IFREG | 0600) ||
        expected.st_uid != AMULE_ID || expected.st_gid != AMULE_ID) {
        if (fd >= 0)
            close(fd);
        return fail(ENODATA);
    }
    if (rename_new(incoming, name, stage)) {
        int error = errno;
        close(fd);
        return fail(error);
    }
    /* No service or share identity can replace this captured name. Check
     * that the name still denotes the originally pinned, attested inode. */
    int error = 0;
    if (fstatat(stage, name, &captured, AT_SYMLINK_NOFOLLOW) ||
        expected.st_dev != captured.st_dev || expected.st_ino != captured.st_ino ||
        !received(fd, name, &captured) || captured.st_mode != (S_IFREG | 0600) ||
        captured.st_uid != AMULE_ID || captured.st_gid != AMULE_ID)
        error = ESTALE;
    else if (fsync(stage) || fsync(incoming) || fchown(fd, share_uid, MEDIA_ID) ||
             fchmod(fd, 0640) || fsync(fd))
        error = errno;
    else if (!still_at(volume, dest_path, destination) || !still_at(volume, "amule", branch) ||
             !still_at(branch, incoming_name, incoming))
        error = ESTALE;
    else if (!no_acl(destination, "system.posix_acl_default"))
        error = EPERM;
    else if (rename_new(stage, name, destination))
        error = errno;
    else {
        *committed = true;
        if (fsync(destination) || fsync(stage))
            error = errno;
    }
    if (fd >= 0)
        close(fd);
    if (!*committed && restore(stage, incoming, name, share_uid))
        return fail(ESTALE);
    return error ? fail(error) : 0;
}
