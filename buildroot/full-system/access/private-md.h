#ifndef REVIVAL_PRIVATE_MD_H
#define REVIVAL_PRIVATE_MD_H
/* The caller verifies the owned md0 mount, serializes storage and all
 * publishers, and quiesces writers before provisioning. No mount operations. */
#include <linux/fs.h>
#include <dirent.h>
#include <sys/ioctl.h>
#include <sys/vfs.h>
#include "private-volume.h"

#define PRIVATE_MD_NAME ".revival:private"
#define PRIVATE_MD_GID 457
#define PRIVATE_MD_SEAL "trusted.revival.private-md"

static inline unsigned long long private_md_mount_id(int fd)
{
    char path[64], line[128];
    snprintf(path, sizeof(path), "/proc/self/fdinfo/%d", fd);
    FILE *info = fopen(path, "re");
    if (!info)
        return 0;
    unsigned long long id = 0;
    while (fgets(line, sizeof(line), info))
        if (sscanf(line, "mnt_id: %llu", &id) == 1)
            break;
    fclose(info);
    return id;
}

static inline bool private_md_root(int fd)
{
    struct stat status;
    struct statfs fs;
    return fd >= 0 && !fstat(fd, &status) && S_ISDIR(status.st_mode) &&
        status.st_ino == 2 && (status.st_mode & 0111) == 0111 &&
        !(status.st_mode & S_ISGID) && private_no_acl(fd) &&
        !fstatfs(fd, &fs) && fs.f_type == 0xef53;
}

static inline bool private_md_missing(int datafd)
{
    struct stat status;
    return private_md_root(datafd) &&
        fstatat(datafd, PRIVATE_MD_NAME, &status, AT_SYMLINK_NOFOLLOW) < 0 && errno == ENOENT;
}

static inline bool private_md_named(int parent, const char *name, int child)
{
    struct stat known, current;
    unsigned long long mount = private_md_mount_id(parent);
    return mount && mount == private_md_mount_id(child) && !fstat(child, &known) &&
        !fstatat(parent, name, &current, AT_SYMLINK_NOFOLLOW) &&
        S_ISDIR(current.st_mode) && current.st_dev == known.st_dev && current.st_ino == known.st_ino;
}

static inline bool private_md_authentic(int anchor, int areas)
{
    int flags;
    char a[32], b[32];
    return !ioctl(anchor, FS_IOC_GETFLAGS, &flags) && (flags & FS_IMMUTABLE_FL) &&
        fgetxattr(anchor, PRIVATE_MD_SEAL, a, sizeof(a)) == 32 &&
        fgetxattr(areas, PRIVATE_MD_SEAL, b, sizeof(b)) == 32 &&
        !memcmp(a, b, sizeof(a));
}

/* Stage under an unpredictable name in an initially root-only directory. No replacement,
 * adoption, cleanup by name or modification of an existing destination.
 * An interrupted creation is left for explicit operator reconciliation. */
static inline bool private_md_provision(int datafd)
{
    unsigned char nonce[48];
    if (getrandom(nonce, sizeof(nonce), GRND_NONBLOCK) != (ssize_t)sizeof(nonce))
        return false;
    char temporary[64] = PRIVATE_MD_NAME "-";
    size_t start = strlen(temporary);
    for (size_t i = 0; i < 16; ++i)
        snprintf(temporary + start + 2*i, 3, "%02x", (unsigned)nonce[i]);
    if (mkdirat(datafd, temporary, 0700))
        return false;
    int anchor = private_child(datafd, temporary, 0, 0700);
    if (anchor < 0)
        return false;
    int areas = -1, flags;
    bool ok = private_md_named(datafd, temporary, anchor) &&
        !mkdirat(anchor, "areas", 0700) && (areas = private_child(anchor, "areas", 0, 0700)) >= 0 &&
        private_md_named(anchor, "areas", areas) &&
        !fsetxattr(anchor, PRIVATE_MD_SEAL, nonce + 16, 32, XATTR_CREATE) &&
        !fsetxattr(areas, PRIVATE_MD_SEAL, nonce + 16, 32, XATTR_CREATE) &&
        !fchmod(areas, 0711) && !fchown(anchor, 0, PRIVATE_MD_GID) &&
        !fchmod(anchor, 0710) && !fsync(areas) && !fsync(anchor) &&
        private_md_named(datafd, temporary, anchor) &&
        !renameat2(datafd, temporary, datafd, PRIVATE_MD_NAME, RENAME_NOREPLACE) &&
        private_md_named(datafd, PRIVATE_MD_NAME, anchor) &&
        !ioctl(anchor, FS_IOC_GETFLAGS, &flags);
    if (ok) {
        flags |= FS_IMMUTABLE_FL;
        ok = !ioctl(anchor, FS_IOC_SETFLAGS, &flags) && !fsync(anchor) && !fsync(datafd) &&
            private_md_authentic(anchor, areas) && private_md_named(anchor, "areas", areas) &&
            private_md_named(datafd, PRIVATE_MD_NAME, anchor);
    }
    if (areas >= 0) close(areas);
    close(anchor);
    return ok;
}

/* Only initial creation can be reconciled. Never infer ownership from
 * a pathname, accept populated trees, or change permissions on recovery. */
static inline bool private_md_contents(int fd, const char *only)
{
    int copy = openat(fd, ".", O_DIRECTORY | O_RDONLY | O_CLOEXEC);
    if (copy < 0) return false;
    DIR *dir = fdopendir(copy);
    if (!dir) { close(copy); return false; }
    errno = 0;
    struct dirent *entry;
    while ((entry = readdir(dir))) {
        const char *name = entry->d_name;
        if (strcmp(name, ".") && strcmp(name, "..") && (!only || strcmp(name, only)))
            break;
    }
    bool ok = !entry && !errno;
    return !closedir(dir) && ok;
}

static inline bool private_md_below(const char *path, const char *base)
{
    size_t n = strlen(base);
    return !strncmp(path, base, n) && (!path[n] || path[n] == '/');
}

static inline bool private_md_mounts(FILE *file, dev_t device, unsigned long long source,
                                     bool write)
{
    char expected[32];
    snprintf(expected, sizeof(expected), "%u:%u", major(device), minor(device));
    size_t capacity = 0;
    char *line = NULL;
    bool data_seen = false;
    while (getline(&line, &capacity, file) >= 0) {
        char *save;
        char *id = strtok_r(line, " ", &save);
        char *parent = strtok_r(NULL, " ", &save);
        char *dev = strtok_r(NULL, " ", &save);
        char *root = strtok_r(NULL, " ", &save);
        char *path = strtok_r(NULL, " ", &save);
        char *options = strtok_r(NULL, " ", &save);
        if (!id || !parent || !dev || !root || !path || !options)
            goto invalid;
        if (strcmp(path, DATA)) {
            if (private_md_below(path, DATA "/" PRIVATE_MD_NAME) ||
                (!strcmp(dev, expected) && (!strcmp(root, "/") ||
                 private_md_below(root, "/" PRIVATE_MD_NAME))))
                goto invalid;
            continue;
        }
        if (strcmp(dev, expected) || strcmp(root, "/") ||
            strtoull(id, NULL, 10) != source || data_seen)
            goto invalid;
        char *sep;
        do {
            sep = strtok_r(NULL, " ", &save);
        } while (sep && strcmp(sep, "-"));
        char *type = strtok_r(NULL, " ", &save);
        char *backing = strtok_r(NULL, " ", &save);
        char *super = strtok_r(NULL, " \n", &save);
        if (!type || strcmp(type, "ext4") || !backing || !super ||
            (write && strcmp(super, "rw") && strncmp(super, "rw,", 3)))
            goto invalid;
        /* Inherited GIDs would invalidate the root-only staging contract. */
        for (char *opt = strtok_r(super, ",", &save); opt; opt = strtok_r(NULL, ",", &save))
            if (!strcmp(opt, "grpid") || !strcmp(opt, "bsdgroups"))
                goto invalid;
        bool ro = false, rw = false;
        for (char *opt = strtok_r(options, ",", &save); opt; opt = strtok_r(NULL, ",", &save)) {
            ro |= !strcmp(opt, "ro");
            rw |= !strcmp(opt, "rw");
        }
        if (rw == ro || (write && !rw))
            goto invalid;
        data_seen = true;
    }
    free(line);
    return data_seen && feof(file) && !ferror(file);
invalid:
    free(line);
    return false;
}

static inline bool private_md_topology(int datafd, bool write)
{
    struct stat status;
    unsigned long long mount = private_md_mount_id(datafd);
    if (!mount || !private_md_root(datafd) || fstat(datafd, &status))
        return false;
    FILE *file = fopen("/proc/self/mountinfo", "re");
    if (!file)
        return false;
    bool ok = private_md_mounts(file, status.st_dev, mount, write);
    fclose(file);
    return ok;
}

/* Separate offline action after a stop between rename and SETFLAGS.
 * A valid anchor, foreign path, mismatched seals or any data must be left alone. */
static inline bool private_md_reconcile(int data)
{
    if (!private_md_topology(data, true)) return false;
    int anchor = private_child(data, PRIVATE_MD_NAME, PRIVATE_MD_GID, 0710);
    if (anchor < 0) return false;
    int areas = private_child(anchor, "areas", 0, 0711);
    int flags;
    char a[32], b[32];
    bool ok = areas >= 0 && !ioctl(anchor, FS_IOC_GETFLAGS, &flags) &&
        !(flags & FS_IMMUTABLE_FL) &&
        fgetxattr(anchor, PRIVATE_MD_SEAL, a, sizeof(a)) == 32 &&
        fgetxattr(areas, PRIVATE_MD_SEAL, b, sizeof(b)) == 32 &&
        !memcmp(a, b, sizeof(a)) && private_md_contents(areas, NULL) &&
        private_md_contents(anchor, "areas") && !fsync(areas) &&
        private_md_named(data, PRIVATE_MD_NAME, anchor) && private_md_named(anchor, "areas", areas);
    if (ok) {
        flags |= FS_IMMUTABLE_FL;
        ok = !ioctl(anchor, FS_IOC_SETFLAGS, &flags) && !fsync(anchor) && !fsync(data) &&
            private_md_named(data, PRIVATE_MD_NAME, anchor) && private_md_named(anchor, "areas", areas) &&
            private_md_authentic(anchor, areas);
    }
    if (areas >= 0) close(areas);
    close(anchor);
    return ok;
}

static inline int private_md_checked(int datafd, bool create, bool write)
{
    if (!private_md_topology(datafd, write) ||
        (create && private_md_missing(datafd) && !private_md_provision(datafd)))
        return -1;
    int anchor = private_child(datafd, PRIVATE_MD_NAME, PRIVATE_MD_GID, 0710);
    if (anchor < 0)
        return -1;
    int areas = private_child(anchor, "areas", 0, 0711);
    if (areas >= 0 && (!private_md_authentic(anchor, areas) ||
        !private_md_named(anchor, "areas", areas) || !private_md_named(datafd, PRIVATE_MD_NAME, anchor))) {
        close(areas);
        areas = -1;
    }
    close(anchor);
    return areas;
}

static inline int private_md_open(int datafd, bool create)
{
    return private_md_checked(datafd, create, create);
}

static inline bool private_md_view_ok(int datafd, int areasfd, bool write)
{
    struct stat known, current;
    int checked = private_md_checked(datafd, false, write);
    if (checked < 0)
        return false;
    unsigned long long mount = private_md_mount_id(datafd);
    bool same = mount && mount == private_md_mount_id(areasfd) &&
        !fstat(checked, &known) && !fstat(areasfd, &current) &&
        known.st_ino == current.st_ino && known.st_dev == current.st_dev;
    close(checked);
    if (!same)
        return false;
    return same;
}
#endif
