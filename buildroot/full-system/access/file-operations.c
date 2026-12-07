#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "file-operations.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

#if __has_include(<linux/openat2.h>)
#include <linux/openat2.h>
#else
/* The deployed 6.12 kernel implements these flags with older SDK headers. */
struct open_how { unsigned long long flags, mode, resolve; };
#define RESOLVE_NO_XDEV 0x01
#define RESOLVE_NO_SYMLINKS 0x04
#define RESOLVE_BENEATH 0x08
#endif

#if defined(__arm__)
#ifndef SYS_openat2
#define SYS_openat2 (__NR_SYSCALL_BASE + 437)
#endif
#ifndef SYS_faccessat2
#define SYS_faccessat2 (__NR_SYSCALL_BASE + 439)
#endif
#endif

#ifndef AT_EMPTY_PATH
#define AT_EMPTY_PATH 0x1000
#endif

enum { PAGE_ENTRIES = 64, PAGE_SCAN = 256 };

static int fail(int error)
{
    errno = error;
    return -1;
}

static bool component(const char *text, size_t length)
{
    if (!length || length > NAME_MAX ||
        (length == 1 && text[0] == '.') ||
        (length == 2 && !memcmp(text, "..", 2)))
        return false;
    for (size_t i = 0; i < length; i++) {
        unsigned char byte = text[i];
        if (byte == '/' || byte < ' ' || byte == 127)
            return false;
    }
    return true;
}

static bool relative_path(const char *path)
{
    if (!path || strnlen(path, REVIVAL_FILES_MAX_PATH + 1) > REVIVAL_FILES_MAX_PATH)
        return false;
    if (!*path)
        return true;
    const char *part = path;
    while (true) {
        const char *slash = strchr(part, '/');
        if (!component(part, slash ? (size_t)(slash - part) : strlen(part)))
            return false;
        if (!slash)
            return true;
        part = slash + 1;
    }
}

static bool name_valid(const char *name)
{
    return name && component(name, strnlen(name, NAME_MAX + 1));
}

static int pinned(int base, const char *path, unsigned long long flags)
{
    struct open_how how = {
        .flags = flags | O_CLOEXEC,
        .resolve = RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS | RESOLVE_NO_XDEV,
    };
    return syscall(SYS_openat2, base, *path ? path : ".", &how, sizeof(how));
}

int revival_files_open_directory(int root_fd, const char *relative)
{
    if (root_fd < 0 || !relative_path(relative))
        return fail(EINVAL);
    return pinned(root_fd, relative, O_PATH | O_DIRECTORY);
}

static int write_access(int directory)
{
    return syscall(SYS_faccessat2, directory, "", W_OK | X_OK, AT_EACCESS | AT_EMPTY_PATH);
}

static bool ordinary(mode_t mode)
{
    return S_ISREG(mode) || S_ISDIR(mode) || S_ISLNK(mode);
}

static bool same_object(const struct stat *first, const struct stat *second)
{
    return first->st_dev == second->st_dev && first->st_ino == second->st_ino &&
        (first->st_mode & S_IFMT) == (second->st_mode & S_IFMT);
}

/* Validate the pathname again before changing its pinned directory. The caller
 * must still constrain concurrent reparents across its authorization boundary.
 */
static int verify_reference(int root, const char *path, int expected, bool directory)
{
    int observed = pinned(root, path, O_PATH | (directory ? O_DIRECTORY : O_NOFOLLOW));
    if (observed < 0)
        return -1;
    struct stat wanted, current;
    int error = 0;
    if (fstat(expected, &wanted) || fstat(observed, &current))
        error = errno;
    else if (!same_object(&wanted, &current))
        error = ESTALE;
    close(observed);
    return error ? fail(error) : 0;
}

static bool can_change(const struct stat *directory, const struct stat *entry)
{
    if (!ordinary(entry->st_mode))
        return false;
    uid_t user = geteuid();
    return !(directory->st_mode & S_ISVTX) || user == 0 ||
        directory->st_uid == user || entry->st_uid == user;
}

static const char *file_kind(mode_t mode)
{
    if (S_ISDIR(mode)) return "directory";
    if (S_ISREG(mode)) return "file";
    if (S_ISLNK(mode)) return "link";
    return "other";
}

static int append_entry(json_t *entries, int directory, const char *name,
                        const struct stat *parent, bool writable)
{
    if (!name_valid(name))
        return 0;
    json_t *display_name = json_string(name);
    /* A UTF-8 API cannot round-trip a filesystem name with invalid encoding. */
    if (!display_name)
        return 0;
    int fd = pinned(directory, name, O_PATH | O_NOFOLLOW);
    if (fd < 0) {
        int error = errno;
        json_decref(display_name);
        /* An independently mounted entry is outside the authorized listing. */
        return error == ENOENT || error == EXDEV ? 0 : fail(error);
    }
    struct stat entry;
    int error = 0;
    if (fstat(fd, &entry))
        error = errno;
    bool change = !error && writable && can_change(parent, &entry);
    bool receive = !error && writable && S_ISDIR(entry.st_mode) && write_access(fd) == 0;
    close(fd);
    if (error) {
        json_decref(display_name);
        return fail(error);
    }
    json_t *item = json_pack("{s:o,s:s,s:I,s:I,s:b,s:b,s:b,s:b}",
                            "name", display_name, "kind", file_kind(entry.st_mode),
                            "size", (json_int_t)(S_ISREG(entry.st_mode) ? entry.st_size : 0),
                            "mtime", (json_int_t)entry.st_mtime,
                            "can_rename", change, "can_move", change,
                            "can_delete", change, "can_receive", receive);
    if (!item || json_array_append_new(entries, item))
        return fail(ENOMEM);
    return 0;
}

json_t *revival_files_list(int root_fd, const char *share, const char *relative,
                          size_t offset, bool writable)
{
    if (root_fd < 0 || !name_valid(share) || !relative_path(relative) ||
        offset >= REVIVAL_FILES_MAX_OFFSET) {
        errno = EINVAL;
        return NULL;
    }
    int directory = pinned(root_fd, relative, O_RDONLY | O_DIRECTORY);
    if (directory < 0)
        return NULL;
    DIR *stream = fdopendir(directory);
    if (!stream) {
        int error = errno;
        close(directory);
        errno = error;
        return NULL;
    }
    struct stat parent;
    json_t *entries = NULL;
    json_t *result = NULL;
    int error = 0;
    if (fstat(directory, &parent)) {
        error = errno;
        goto finish;
    }
    writable = writable && write_access(directory) == 0;
    entries = json_array();
    if (!entries) {
        error = ENOMEM;
        goto finish;
    }

    size_t position = 0;
    bool more = false;
    while (true) {
        errno = 0;
        struct dirent *entry = readdir(stream);
        if (!entry) {
            error = errno;
            break;
        }
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, ".."))
            continue;
        if (position >= REVIVAL_FILES_MAX_OFFSET || position >= offset + PAGE_SCAN ||
            json_array_size(entries) == PAGE_ENTRIES) {
            more = true;
            break;
        }
        if (position++ < offset)
            continue;
        if (append_entry(entries, directory, entry->d_name, &parent, writable)) {
            error = errno;
            break;
        }
    }
    if (error)
        goto finish;
    bool truncated = more && position == REVIVAL_FILES_MAX_OFFSET;
    json_t *next = more && !truncated ? json_integer(position) : json_null();
    if (!next) {
        error = ENOMEM;
        goto finish;
    }
    result = json_pack("{s:s,s:s,s:O,s:o,s:b,s:b}",
                       "share", share, "path", relative, "entries", entries,
                       "next_offset", next, "writable", writable,
                       "truncated", truncated);
    if (!result)
        error = ENOMEM;

finish:
    json_decref(entries);
    closedir(stream);
    if (error)
        errno = error;
    return result;
}

int revival_files_mutate(int root_fd, const char *action, const char *relative,
                         const char *name, const char *destination,
                         const char *new_name, bool writable)
{
    if (root_fd < 0 || !action || !relative_path(relative) || !name_valid(name))
        return fail(EINVAL);
    bool move = !strcmp(action, "move");
    bool rename = !strcmp(action, "rename");
    bool remove = !strcmp(action, "delete");
    bool create = !strcmp(action, "mkdir");
    if ((!move && !rename && !remove && !create) ||
        (move ? !relative_path(destination) : destination != NULL) ||
        (rename ? !name_valid(new_name) : new_name != NULL))
        return fail(EINVAL);
    if (!writable)
        return fail(EROFS);
    if ((move && !strcmp(relative, destination)) || (rename && !strcmp(name, new_name)))
        return fail(EINVAL);

    int parent = revival_files_open_directory(root_fd, relative);
    if (parent < 0)
        return -1;
    int target = -1;
    int entry = -1;
    int error = 0;
    struct stat info;

    if (write_access(parent)) {
        error = errno;
        goto finish;
    }
    if (create) {
        if (verify_reference(root_fd, relative, parent, true)) {
            error = errno;
            goto finish;
        }
        mode_t previous_mask = umask(022);
        if (mkdirat(parent, name, 0777))
            error = errno;
        umask(previous_mask);
        goto finish;
    }
    entry = pinned(parent, name, O_PATH | O_NOFOLLOW);
    if (entry < 0 || fstat(entry, &info)) {
        error = errno;
        goto finish;
    }
    if (!ordinary(info.st_mode)) {
        error = EOPNOTSUPP;
        goto finish;
    }
    if (move) {
        target = revival_files_open_directory(root_fd, destination);
        if (target < 0 || write_access(target) ||
            verify_reference(root_fd, destination, target, true)) {
            error = errno;
            goto finish;
        }
    }
    if (verify_reference(root_fd, relative, parent, true) ||
        verify_reference(parent, name, entry, false)) {
        error = errno;
        goto finish;
    }
    if (remove) {
        if (unlinkat(parent, name, S_ISDIR(info.st_mode) ? AT_REMOVEDIR : 0))
            error = errno;
    } else if (renameat2(parent, name, move ? target : parent,
                         move ? name : new_name, RENAME_NOREPLACE)) {
        error = errno;
    }

finish:
    if (target >= 0) close(target);
    if (entry >= 0) close(entry);
    close(parent);
    return error ? fail(error) : 0;
}

const char *revival_files_error(int error)
{
    switch (error) {
    case EINVAL:
    case ENAMETOOLONG: return "invalid";
    case EACCES:
    case EPERM: return "forbidden";
    case EROFS: return "read_only";
    case ENOENT: return "not_found";
    case EEXIST: return "name_conflict";
    case ENOTEMPTY: return "not_empty";
    case EXDEV:
    case ENOTDIR:
    case ELOOP:
    case EOPNOTSUPP: return "unsafe_path";
    case ESTALE:
    case EAGAIN:
    case EISDIR: return "changed";
    case EBUSY: return "busy";
    case ENOSYS:
    case ENOMEM: return "unavailable";
    default: return "io_error";
    }
}
