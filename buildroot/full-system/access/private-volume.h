#ifndef REVIVAL_PRIVATE_VOLUME_H
#define REVIVAL_PRIVATE_VOLUME_H

#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/xattr.h>
#include <unistd.h>
#include "publication.h"
#include "share-policy.h"

#ifdef PRIVATE_RAID
#define PRIVATE_ROOT DATA "/.revival:private/areas"
#else
#define PRIVATE_ROOT "/srv/revival/private"
#endif
/* Members can write the directory. A user.* xattr would be writable by them. */
#define PRIVATE_SEAL "trusted.revival.private"

static inline bool private_no_acl(int fd)
{
    const char *attrs[] = {"system.posix_acl_access", "system.posix_acl_default"};
    for (size_t i = 0; i < 2; i++)
        if (fgetxattr(fd, attrs[i], NULL, 0) >= 0 || (errno != ENODATA && errno != EOPNOTSUPP))
            return false;
    return true;
}

#ifdef PRIVATE_RAID
static int private_volume_open(bool write);
#else
/* Linux mountinfo paths quote whitespace. The reserved path needs no escapes.
 * Reject every other occurrence of this device, including binds of subtrees. */
static inline bool private_mount_matches(FILE *mounts, dev_t device, bool need_write)
{
    char expected[32];
    snprintf(expected, sizeof(expected), "%u:%u", major(device), minor(device));
    size_t capacity = 0;
    char *line = NULL;
    bool found = false;
    while (getline(&line, &capacity, mounts) >= 0) {
        char *save;
        char *part = strtok_r(line, " ", &save);
        for (int i = 1; part && i < 3; i++)
            part = strtok_r(NULL, " ", &save);
        char *root = strtok_r(NULL, " ", &save);
        char *path = strtok_r(NULL, " ", &save);
        char *options = strtok_r(NULL, " ", &save);
        if (!part || !root || !path || !options ||
            !strncmp(path, PRIVATE_ROOT "/", sizeof(PRIVATE_ROOT)))
            goto invalid;
        if (strcmp(path, PRIVATE_ROOT)) {
            if (!strcmp(part, expected))
                goto invalid;
            continue;
        }
        char *separator;
        do {
            separator = strtok_r(NULL, " ", &save);
        } while (separator && strcmp(separator, "-"));
        char *type = strtok_r(NULL, " ", &save);
        if (found || strcmp(part, expected) || strcmp(root, "/") ||
            !type || strcmp(type, "ext4"))
            goto invalid;
        bool rw = false, ro = false, nodev = false, nosuid = false, noexec = false;
        for (char *opt = strtok_r(options, ",", &save); opt; opt = strtok_r(NULL, ",", &save)) {
            rw |= !strcmp(opt, "rw");
            ro |= !strcmp(opt, "ro");
            nodev |= !strcmp(opt, "nodev");
            nosuid |= !strcmp(opt, "nosuid");
            noexec |= !strcmp(opt, "noexec");
        }
        if (rw == ro || (need_write && !rw) || !nodev || !nosuid || !noexec)
            goto invalid;
        found = true;
    }
    free(line);
    return found && feof(mounts) && !ferror(mounts);
invalid:
    free(line);
    return false;
}

static inline bool private_parent_ok(const struct stat *info)
{
    return S_ISDIR(info->st_mode) && !info->st_uid && !info->st_gid &&
           !(info->st_mode & 0022) && (info->st_mode & 0001);
}

/* The caller serializes mount changes and the service lifecycle. The fd pins
 * this check, not subsequent opens by a service after its configuration. */
static inline int private_volume_open(bool need_write)
{
    if (!initial_mount_namespace())
        return -1;
    const int flags = O_DIRECTORY | O_RDONLY | O_CLOEXEC | O_NOFOLLOW;
    const char *parts[] = {"srv", "revival", "private"};
    int fd = open("/", flags);
    struct stat info;
    for (size_t i = 0; i < sizeof(parts) / sizeof(*parts); i++) {
        if (fd < 0)
            return -1;
        int next = fstat(fd, &info) == 0 && private_parent_ok(&info) ?
            openat(fd, parts[i], flags) : -1;
        close(fd);
        fd = next;
    }
    if (fd < 0)
        return -1;
    FILE *mounts = fopen("/proc/self/mountinfo", "re");
    bool okay = mounts && !fstat(fd, &info) && info.st_mode == (S_IFDIR | 0711) &&
        !info.st_uid && !info.st_gid && info.st_ino == 2 && private_no_acl(fd) &&
        private_mount_matches(mounts, info.st_dev, need_write) &&
        (!need_write || !faccessat(fd, ".", W_OK | X_OK, AT_EACCESS));
    if (mounts)
        fclose(mounts);
    if (!okay) {
        close(fd);
        return -1;
    }
    return fd;
}

#endif

static inline bool private_volume_available(bool write)
{
    int fd = private_volume_open(write);
    if (fd < 0)
        return false;
    close(fd);
    return true;
}

static inline bool private_volume_ready(void)
{
    return private_volume_available(true);
}

static inline bool private_gid_ok(gid_t gid)
{
    return gid >= MANAGED_FIRST_GID && gid <= MANAGED_LAST_GID;
}

static inline int private_child(int root, const char *name, gid_t gid, mode_t mode)
{
    int fd = openat(root, name, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    struct stat base, info;
    if (fd < 0)
        return -1;
    if (fstat(root, &base) || fstat(fd, &info) || info.st_dev != base.st_dev ||
        info.st_mode != (S_IFDIR | mode) || info.st_uid || info.st_gid != gid ||
        !private_no_acl(fd)) {
        close(fd);
        return -1;
    }
    return fd;
}

static inline bool private_token_ok(const char *token)
{
    return token && strlen(token) == 32 && strspn(token, "0123456789abcdef") == 32;
}

static inline bool private_area_matches(int root, const char *name, gid_t gid,
                                        const char *token, bool sync)
{
    int fd = private_child(root, name, gid, 02770);
    if (fd < 0)
        return false;
    char seal[32];
    bool okay = fgetxattr(fd, PRIVATE_SEAL, seal, sizeof(seal)) == (ssize_t)sizeof(seal) &&
        !memcmp(token, seal, sizeof(seal)) && (!sync || (!fsync(fd) && !fsync(root)));
    close(fd);
    return okay;
}

static inline bool private_area_valid(gid_t gid, const char *token)
{
    if (!private_gid_ok(gid) || !private_token_ok(token))
        return false;
    int root = private_volume_open(false);
    if (root < 0)
        return false;
    char name[16];
    snprintf(name, sizeof(name), "g%u", (unsigned)gid);
    bool okay = private_area_matches(root, name, gid, token, false);
    close(root);
    return okay;
}

#define PRIVATE_STAGE_SEAL "trusted.revival.private-stage"

/* In the verified root only the serialized service can add, rename or remove
 * entries. A retry addresses the same reservation, never a new random tree. */
static inline void private_paths(gid_t gid, const char *token, char name[16], char stage[48])
{
    snprintf(name, 16, "g%u", (unsigned)gid);
    snprintf(stage, 48, ".stage-%s", token);
}

static inline bool private_missing(int parent, const char *name)
{
    struct stat status;
    return fstatat(parent, name, &status, AT_SYMLINK_NOFOLLOW) < 0 && errno == ENOENT;
}

/* Cancel only when both names are certainly absent on the writable volume.
 * In particular, symlinks, I/O errors and unverified leftovers block cancel. */
static inline bool private_area_absent(gid_t gid, const char *token)
{
    if (!private_gid_ok(gid) || !private_token_ok(token))
        return false;
    int root = private_volume_open(true);
    if (root < 0)
        return false;
    char name[16], temporary[48];
    private_paths(gid, token, name, temporary);
    bool okay = private_missing(root, name) && private_missing(root, temporary) && !fsync(root);
    close(root);
    return okay;
}

static inline bool private_same_directory(int parent, const char *name, int child)
{
    struct stat held, current;
    return child >= 0 && !fstat(child, &held) && S_ISDIR(held.st_mode) &&
        !fstatat(parent, name, &current, AT_SYMLINK_NOFOLLOW) && S_ISDIR(current.st_mode) &&
        held.st_dev == current.st_dev && held.st_ino == current.st_ino;
}

/* The caller has persisted this token with access disabled. Keep the staging
 * parent root-only even after the inner directory receives its group mode.
 * Recovery requires both distinct seals before publishing a prior child.
 * An interrupted, unsealed mkdir needs explicit operator reconciliation. */
static inline bool private_area_create(gid_t gid, const char *token)
{
    if (!private_gid_ok(gid) || !private_token_ok(token))
        return false;
    int root = private_volume_open(true);
    if (root < 0)
        return false;
    char name[16], temporary[48], seal[32];
    private_paths(gid, token, name, temporary);
    bool okay = false, ours = false;
    int stage = -1, fd = -1;
    struct stat status;
    bool published = !fstatat(root, name, &status, AT_SYMLINK_NOFOLLOW);
    if (published) {
        if (!private_area_matches(root, name, gid, token, true))
            goto done;
        if (private_missing(root, temporary)) {
            okay = true;
            goto done;
        }
    } else if (errno != ENOENT) {
        goto done;
    }
    bool fresh = !published && !mkdirat(root, temporary, 0700);
    if (!fresh && !published && errno != EEXIST)
        goto done;
    stage = private_child(root, temporary, 0, 0700);
    if (stage < 0 || !private_same_directory(root, temporary, stage))
        goto done;
    if (fresh) {
        ours = true;
        if (fsetxattr(stage, PRIVATE_STAGE_SEAL, token, 32, XATTR_CREATE))
            goto done;
    } else {
        if (fgetxattr(stage, PRIVATE_STAGE_SEAL, seal, sizeof(seal)) != 32 ||
            memcmp(token, seal, sizeof(seal)))
            goto done;
        ours = true;
    }
    if (!published) {
        if (!mkdirat(stage, "area", 0700)) {
            fd = private_child(stage, "area", 0, 0700);
            if (fd < 0 || fchown(fd, 0, gid) ||
                fsetxattr(fd, PRIVATE_SEAL, token, 32, XATTR_CREATE) || fchmod(fd, 02770))
                goto done;
        } else if (errno != EEXIST || fresh) {
            goto done;
        }
        if (!private_area_matches(stage, "area", gid, token, true) ||
            !private_same_directory(root, temporary, stage) ||
            (fd >= 0 && !private_same_directory(stage, "area", fd)) ||
            renameat2(stage, "area", root, name, RENAME_NOREPLACE))
            goto done;
        published = true;
    }
    okay = !fsync(stage) && private_same_directory(root, temporary, stage) &&
        !unlinkat(root, temporary, AT_REMOVEDIR) &&
        private_area_matches(root, name, gid, token, true);
done:
    /* Compensate only this call's still-pinned, empty objects. A previous
     * sealed child is retained for retry. Never touch the final name here. */
    if (!okay && !published && ours && private_same_directory(root, temporary, stage)) {
        if (private_same_directory(stage, "area", fd))
            (void)unlinkat(stage, "area", AT_REMOVEDIR);
        if (!unlinkat(root, temporary, AT_REMOVEDIR))
            (void)fsync(root);
    }
    if (fd >= 0) close(fd);
    if (stage >= 0) close(stage);
    close(root);
    return okay;
}

#endif
