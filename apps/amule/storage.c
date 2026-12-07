#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64

#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/fs.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/inotify.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/xattr.h>
#include <unistd.h>

#define DATA "/srv/revival/data"
#define STORAGE "/run/revival-amule/jail/storage"
#define STATE "/var/lib/revival-state/apps/data/amule"
#define IDENTITY "raid.identity"
#define PENDING "raid.pending"
#define MARKER ".revival-amule-id"
#define BRANCH "amule"
#define DIRECTORY (O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
#define REGULAR (O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)

struct volume {
    int fd;
    dev_t device;
    uint64_t mount_id;
};

static void fail(const char *reason)
{
    fprintf(stderr, "aMule storage: %s\n", reason);
    exit(4);
}

static struct stat metadata(int fd)
{
    struct stat status;
    if (fd < 0 || fstat(fd, &status))
        fail("cannot verify open path");
    return status;
}

static int read_mount_id(int fd, uint64_t *id)
{
    char path[64], line[128];
    snprintf(path, sizeof(path), "/proc/self/fdinfo/%d", fd);
    FILE *info = fopen(path, "re");
    if (!info)
        return 0;
    while (fgets(line, sizeof(line), info)) {
        if (sscanf(line, "mnt_id: %" SCNu64, id) == 1) {
            fclose(info);
            return 1;
        }
    }
    fclose(info);
    return 0;
}

static uint64_t mount_id(int fd)
{
    uint64_t id;
    if (!read_mount_id(fd, &id))
        fail("mount identity is unavailable");
    return id;
}

static int expected_name(const char *name)
{
    if (!isalnum((unsigned char)name[0]) || strlen(name) > 48)
        return 0;
    return name[strspn(name, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")] == '\0';
}

static int expected_uuid(const char *uuid)
{
    if (strlen(uuid) != 36)
        return 0;
    for (unsigned i = 0; i < 36; ++i) {
        int separator = i == 8 || i == 13 || i == 18 || i == 23;
        if (separator ? uuid[i] != '-' : !isxdigit((unsigned char)uuid[i]))
            return 0;
    }
    return 1;
}

static void descriptor_path(int fd, char path[64])
{
    snprintf(path, 64, "/proc/self/fd/%d", fd);
}

static void still_named(const struct volume *raid, struct stat original)
{
    int fd = openat(raid->fd, BRANCH, DIRECTORY);
    struct stat now = metadata(fd);
    if (mount_id(fd) != raid->mount_id || now.st_dev != original.st_dev ||
        now.st_ino != original.st_ino)
        fail("registered aMule folder has moved");
    close(fd);
}

static int create_branch(int raid)
{
    char source[64];
    union {
        struct inotify_event align;
        char bytes[4096];
    } buffer;
    unsigned seen = 0;
    unsigned limit = 16;
    int watch = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    descriptor_path(raid, source);
    if (watch < 0 || inotify_add_watch(watch, source, IN_ONLYDIR | IN_CREATE |
            IN_DELETE | IN_MOVED_FROM | IN_MOVED_TO | IN_MOVE_SELF | IN_DELETE_SELF) < 0)
        fail("cannot observe creation on the RAID");
    if (mkdirat(raid, BRANCH, 0711))
        fail("cannot create registered folder, existing folders require administrative review");
    int branch = openat(raid, BRANCH, DIRECTORY);
    if (branch < 0)
        fail("cannot pin new aMule folder");
    /* Directory iteration takes the root inode lock. Any rename visible to
       openat must publish its notification before releasing the same lock. */
    if (syscall(SYS_getdents64, raid, buffer.bytes, sizeof(buffer.bytes)) < 0)
        fail("cannot verify RAID directory state");
    while (limit--) {
        ssize_t length = read(watch, buffer.bytes, sizeof(buffer.bytes));
        if (length < 0 && errno == EAGAIN) {
            close(watch);
            if (seen == 1)
                return branch;
            break;
        }
        if (length <= 0)
            break;
        for (size_t offset = 0; offset < (size_t)length;) {
            struct inotify_event *event = (void *)(buffer.bytes + offset);
            if (event->mask & (IN_Q_OVERFLOW | IN_IGNORED | IN_UNMOUNT | IN_MOVE_SELF | IN_DELETE_SELF))
                fail("RAID changed during aMule folder creation");
            if (event->len && !strcmp(event->name, BRANCH)) {
                if (event->mask != (IN_CREATE | IN_ISDIR) || ++seen != 1)
                    fail("aMule folder changed during creation");
            }
            offset += sizeof(*event) + event->len;
        }
    }
    fail("cannot attest new aMule folder");
    return -1;
}

static ssize_t read_identity(int fd, uint64_t expected_mount, char value[128])
{
    struct stat status = metadata(fd);
    if (status.st_mode != (S_IFREG | 0600) || status.st_uid || status.st_gid ||
        status.st_nlink != 1 || status.st_size <= 0 || status.st_size >= 128 ||
        mount_id(fd) != expected_mount)
        fail("invalid aMule folder identity record");
    ssize_t length = read(fd, value, 128);
    if (length != status.st_size)
        fail("cannot read aMule folder identity");
    value[length] = '\0';
    close(fd);
    return length;
}

static void write_identity(int directory, const char *name, const char *value, size_t length)
{
    int fd = openat(directory, ".", O_WRONLY | O_TMPFILE | O_CLOEXEC, 0600);
    if (fd < 0 || write(fd, value, length) != (ssize_t)length || fsync(fd) ||
        linkat(fd, "", directory, name, AT_EMPTY_PATH) || fsync(directory))
        fail("cannot save aMule folder identity");
    close(fd);
}

static int identity_matches(const char *value, ssize_t length, const char *prefix)
{
    size_t bytes = strlen(prefix);
    return length == (ssize_t)(bytes + 33) && !memcmp(value, prefix, bytes) &&
           strspn(value + bytes, "0123456789abcdef") == 32 && value[bytes + 32] == '\n';
}

static int read_optional(int directory, const char *name)
{
    int fd = openat(directory, name, O_RDONLY | REGULAR);
    if (fd < 0 && errno != ENOENT)
        fail("cannot open aMule folder identity");
    return fd;
}

static int verified_branch(const struct volume *raid, int state, const char *uuid)
{
    int record = read_optional(state, IDENTITY);
    int pending = record < 0 ? read_optional(state, PENDING) : -1;
    int create = record < 0 && pending < 0;
    char nonce[33];
    if (create) {
        unsigned char random[16];
        if (getrandom(random, sizeof(random), 0) != sizeof(random))
            fail("cannot generate aMule folder identity");
        for (size_t i = 0; i < sizeof(random); ++i)
            snprintf(nonce + i * 2, 3, "%02x", random[i]);
    }
    int branch = create ? create_branch(raid->fd) : openat(raid->fd, BRANCH, DIRECTORY);
    struct stat status = metadata(branch);
    if (status.st_dev != raid->device || status.st_uid || status.st_gid ||
        status.st_mode != (S_IFDIR | 0711) || mount_id(branch) != raid->mount_id)
        fail("invalid dedicated aMule folder");
    uint32_t generation;
    if (ioctl(branch, FS_IOC_GETVERSION, &generation))
        fail("cannot verify aMule folder generation");
    char prefix[80], value[128];
    snprintf(prefix, sizeof(prefix), "%s %ju %" PRIu32 " ", uuid, (uintmax_t)status.st_ino,
             generation);
    ssize_t length;
    if (create) {
        length = snprintf(value, sizeof(value), "%s%s\n", prefix, nonce);
        still_named(raid, status);
        if (fsync(raid->fd))
            fail("cannot persist aMule folder on RAID");
        write_identity(state, PENDING, value, length);
    } else {
        length = read_identity(record < 0 ? pending : record, mount_id(state), value);
        if (record >= 0 && !identity_matches(value, length, prefix))
            snprintf(prefix, sizeof(prefix), "%s %ju ", uuid, (uintmax_t)status.st_ino);
        if (!identity_matches(value, length, prefix))
            fail("RAID or aMule folder does not match the saved identity");
    }
    int marker_fd = read_optional(branch, MARKER);
    if (marker_fd >= 0) {
        char marker[128];
        if (read_identity(marker_fd, raid->mount_id, marker) != length ||
            memcmp(value, marker, length))
            fail("RAID marker does not match the saved identity");
    } else if (record < 0) {
        if (fremovexattr(branch, "system.posix_acl_default") &&
            errno != ENODATA && errno != EOPNOTSUPP)
            fail("cannot isolate new aMule directories from inherited ACLs");
        write_identity(branch, MARKER, value, length);
    } else {
        fail("registered aMule folder marker is missing");
    }
    if (record < 0) {
        still_named(raid, status);
        if (renameat2(state, PENDING, state, IDENTITY, RENAME_NOREPLACE) || fsync(state))
            fail("cannot commit the aMule folder identity");
    }
    return branch;
}

static int download_folder(const struct volume *raid, int branch, const char *name, int completed)
{
    int created = mkdirat(branch, name, 0700) == 0;
    if (!created && errno != EEXIST)
        fail("cannot create download folder");
    int fd = openat(branch, name, DIRECTORY);
    struct stat status = metadata(fd);
    mode_t mode = completed ? status.st_mode & ~S_IRWXG : status.st_mode;
    if (status.st_dev != raid->device || mode != (S_IFDIR | 0700) ||
        mount_id(fd) != raid->mount_id)
        fail("invalid download folder");
    if (created) {
        if (fchown(fd, 454, 454))
            fail("cannot assign download folder to the service");
    } else if (status.st_uid != 454 || status.st_gid != 454) {
        fail("existing download folder does not belong to the service");
    }
    return fd;
}

static DIR *directory_entries(int directory)
{
    int fd = openat(directory, ".", DIRECTORY);
    if (fd < 0)
        return NULL;
    DIR *entries = fdopendir(fd);
    if (!entries)
        close(fd);
    return entries;
}

static int private_transfer_stage(int branch)
{
    int fd = openat(branch, ".revival-media-transfer", DIRECTORY);
    if (fd < 0)
        return 0;
    struct stat status;
    uint64_t parent_mount, child_mount;
    int valid = !fstat(fd, &status) && status.st_mode == (S_IFDIR | 0700) &&
        status.st_uid == 0 && status.st_gid == 0 &&
        read_mount_id(branch, &parent_mount) && read_mount_id(fd, &child_mount) &&
        parent_mount == child_mount;
    close(fd);
    return valid;
}

static int only_downloads(int branch, const char *incoming, const char *temporary)
{
    DIR *entries = directory_entries(branch);
    if (!entries)
        return 0;
    unsigned known = 0;
    struct dirent *entry;
    for (;;) {
        errno = 0;
        entry = readdir(entries);
        if (!entry)
            break;
        const char *name = entry->d_name;
        if (!strcmp(name, ".") || !strcmp(name, ".."))
            continue;
        if (!strcmp(name, ".revival-media-transfer") && private_transfer_stage(branch))
            continue;
        if (strcmp(name, incoming) && strcmp(name, temporary) && strcmp(name, MARKER))
            break;
        ++known;
    }
    int exact = !entry && !errno && known == 3;
    closedir(entries);
    return exact;
}

static int no_acl(int fd, const char *attribute)
{
    return fgetxattr(fd, attribute, NULL, 0) < 0 &&
           (errno == ENODATA || errno == EOPNOTSUPP);
}

static int ordinary_partial(int directory, const char *name, uint64_t expected_mount)
{
    struct stat status;
    if (fstatat(directory, name, &status, AT_SYMLINK_NOFOLLOW) || !S_ISREG(status.st_mode))
        return 0;
    int fd = openat(directory, name, O_RDONLY | REGULAR);
    if (fd < 0)
        return 0;
    uint64_t actual_mount;
    int ordinary = !fstat(fd, &status) && S_ISREG(status.st_mode) &&
        !(status.st_mode & (S_ISUID | S_ISGID | S_ISVTX)) && status.st_nlink == 1 &&
        status.st_uid == 454 && status.st_gid == 454 &&
        read_mount_id(fd, &actual_mount) && actual_mount == expected_mount &&
        no_acl(fd, "system.posix_acl_access");
    close(fd);
    return ordinary;
}

static int rename_preserves_access(int incoming, int temporary, uint64_t expected_mount)
{
    /* A copy creates an inode with the incoming default ACL. A rename keeps
       the original ACL, including any inherited by an existing partial. */
    if (!no_acl(incoming, "system.posix_acl_default") ||
        !no_acl(temporary, "system.posix_acl_default"))
        return 0;
    DIR *entries = directory_entries(temporary);
    if (!entries)
        return 0;
    struct dirent *entry;
    int ordinary = 0;
    for (;;) {
        errno = 0;
        entry = readdir(entries);
        if (!entry) {
            ordinary = !errno;
            break;
        }
        size_t length = strlen(entry->d_name);
        if (length > 5 && !strcmp(entry->d_name + length - 5, ".part") &&
            !ordinary_partial(temporary, entry->d_name, expected_mount))
            break;
    }
    closedir(entries);
    return ordinary;
}

static void attach_folder(int fd, const char *target)
{
    char source[64];
    descriptor_path(fd, source);
    /* A private, nonrecursive bind also excludes later host submounts. */
    if (mount(source, target, NULL, MS_BIND, NULL) ||
        mount(NULL, target, NULL, MS_PRIVATE, NULL) ||
        mount(NULL, target, NULL, MS_BIND | MS_REMOUNT | MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL))
        fail("cannot attach isolated download folder");
}

static void bind_folder(int fd, const char *name)
{
    char target[sizeof(STORAGE) + 49];
    snprintf(target, sizeof(target), STORAGE "/%s", name);
    attach_folder(fd, target);
}

static void same_mounted_path(int fd, struct stat expected, uint64_t expected_mount)
{
    struct stat status = metadata(fd);
    if (status.st_dev != expected.st_dev || status.st_ino != expected.st_ino ||
        status.st_mode != expected.st_mode || status.st_uid != expected.st_uid ||
        status.st_gid != expected.st_gid || mount_id(fd) != expected_mount)
        fail("aMule folder identity changed during attachment");
    close(fd);
}

static void bind_downloads(int branch, int incoming, int temporary, const char *incoming_name,
                           const char *temporary_name, uint64_t raid_mount)
{
    struct stat root = metadata(branch);
    struct stat finished = metadata(incoming);
    struct stat unfinished = metadata(temporary);
    int marker_fd = openat(branch, MARKER, O_RDONLY | REGULAR);
    struct stat marker = metadata(marker_fd);
    if (root.st_mode != (S_IFDIR | 0711) || root.st_uid || root.st_gid ||
        marker.st_mode != (S_IFREG | 0600) || marker.st_uid || marker.st_gid ||
        marker.st_dev != root.st_dev || marker.st_nlink != 1 || mount_id(marker_fd) != raid_mount)
        fail("aMule storage root or marker changed before attachment");
    close(marker_fd);

    attach_folder(branch, STORAGE);
    int mounted = open(STORAGE, DIRECTORY);
    uint64_t attached = mount_id(mounted);
    if (attached == raid_mount || !only_downloads(mounted, incoming_name, temporary_name))
        fail("aMule storage layout changed during attachment");
    same_mounted_path(openat(mounted, incoming_name, DIRECTORY), finished, attached);
    same_mounted_path(openat(mounted, temporary_name, DIRECTORY), unfinished, attached);
    same_mounted_path(openat(mounted, MARKER, O_RDONLY | REGULAR), marker, attached);
    same_mounted_path(mounted, root, attached);
    if (!rename_preserves_access(incoming, temporary, raid_mount))
        fail("aMule download permissions changed during attachment");
}

int main(int argc, char **argv)
{
    char *end;
    unsigned major_num, minor_num;
    char trailing;
    if (argc != 7 || geteuid() || !expected_name(argv[1]) || !expected_name(argv[2]) ||
        !strcmp(argv[1], argv[2]) || !expected_uuid(argv[5]) ||
        sscanf(argv[4], "%u:%u%c", &major_num, &minor_num, &trailing) != 2)
        fail("invalid aMule storage request");
    unsigned long min_mib = strtoul(argv[3], &end, 10);
    if (!argv[3][0] || *end || min_mib < 128 || min_mib > 65535)
        fail("invalid free space threshold");
    uintmax_t expected_mount = strtoumax(argv[6], &end, 10);
    if (!expected_mount || *end || strspn(argv[6], "0123456789") != strlen(argv[6]))
        fail("invalid RAID mount identity");
    umask(0);
    struct volume raid = {
        .fd = open(DATA, DIRECTORY),
        .device = makedev(major_num, minor_num),
        .mount_id = expected_mount,
    };
    struct stat raid_status = metadata(raid.fd);
    struct statvfs space;
    if (raid_status.st_dev != raid.device || raid_status.st_uid ||
        mount_id(raid.fd) != raid.mount_id || fstatvfs(raid.fd, &space) ||
        (space.f_flag & ST_RDONLY) || !space.f_frsize)
        fail("production RAID is unavailable for downloads");
    uint64_t required = (uint64_t)min_mib * 1024 * 1024;
    if (space.f_bavail < (required + space.f_frsize - 1) / space.f_frsize)
        fail("insufficient free space on the RAID");
    int state = open(STATE, DIRECTORY);
    struct stat state_status = metadata(state);
    if (state_status.st_mode != (S_IFDIR | 0700) || state_status.st_uid || state_status.st_gid)
        fail("persistent state is unavailable");
    int branch = verified_branch(&raid, state, argv[5]);
    int incoming = download_folder(&raid, branch, argv[1], 1);
    int temporary = download_folder(&raid, branch, argv[2], 0);
    if (metadata(incoming).st_ino == metadata(temporary).st_ino)
        fail("incoming and temporary folders must be separate");
    /* Only the two configured directories can be reached through a common
       view of the root-owned branch. Other existing layouts stay isolated
       by separate binds. The shared mount lets Linux rename completed files. */
    if (only_downloads(branch, argv[1], argv[2]) &&
        rename_preserves_access(incoming, temporary, raid.mount_id)) {
        bind_downloads(branch, incoming, temporary, argv[1], argv[2], raid.mount_id);
    } else {
        bind_folder(incoming, argv[1]);
        bind_folder(temporary, argv[2]);
    }
    still_named(&raid, metadata(branch));
    return 0;
}
