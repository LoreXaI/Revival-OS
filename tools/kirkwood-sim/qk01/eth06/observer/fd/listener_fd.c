#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#define _FILE_OFFSET_BITS 64
#include "listener_fd.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int dir_at(int root, const char *entry)
{
    return openat(root, entry, O_DIRECTORY | O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
}

static int decimal(const char *s, size_t n, uint64_t *value)
{
    if (!n || n > 20 || (n > 1 && s[0] == '0'))
        return -1;
    uint64_t x = 0;
    for (size_t i = 0; i < n; ++i) {
        unsigned d = (unsigned char)s[i] - (unsigned)'0';
        if (d > 9 || x > (UINT64_MAX - d) / 10)
            return -1;
        x = x * 10 + d;
    }
    *value = x;
    return 0;
}

/* Linux stat: field 2 can contain spaces and right parentheses. */
static int identity(int dir, const char *name, uint64_t start,
                    struct listener_fd_counts *count)
{
    int fd = openat(dir, "stat", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return -1;
    char data[4096], extra;
    count->stat_reads++;
    ssize_t n = read(fd, data, sizeof data);
    int ok = n > 0 && (size_t)n < sizeof data && data[n-1] == '\n' &&
             !memchr(data, 0, (size_t)n) && !memchr(data, '\n', (size_t)n-1) &&
             read(fd, &extra, 1) == 0;
    if (close(fd) || !ok)
        return -1;
    data[n-1] = 0;
    size_t len = strlen(name);
    if (strncmp(data, name, len) || strncmp(data + len, " (", 2))
        return -1;
    const char *s = strrchr(data, ')');
    if (!s || s[1] != ' ')
        return -1;
    s += 2;
    for (unsigned field = 3; field < 22; ++field) {
        const char *space = strchr(s, ' ');
        if (!space || space == s)
            return -1;
        s = space + 1;
    }
    const char *end = strchr(s, ' ');
    uint64_t found;
    if (!end || decimal(s, (size_t)(end - s), &found) || found != start)
        return -1;
    return 0;
}

static int match(int dir, const char *entry, const char *target,
                 struct listener_fd_counts *count)
{
    char buf[32];
    count->link_reads++;
    ssize_t n = readlinkat(dir, entry, buf, sizeof buf);
    if (n <= 0)
        return -1;
    /* A truncated link cannot match the shorter expected string. */
    return (size_t)n == strlen(target) && !memcmp(buf, target, (size_t)n);
}

/* Collect the complete glob before reading any link.  A different readdir
 * order must not hide a failure visited by the reference LC_ALL=C shell.
 * Fixed storage, bounded insertion sort, no allocations per entry. */
static int inspect(DIR *stream, const char *target, unsigned limit,
                   struct listener_fd_counts *count)
{
    char names[LISTENER_FD_LIMIT][11];
    unsigned used = 0, dots = 0;
    for (;;) {
        errno = 0;
        const struct dirent *entry = readdir(stream);
        if (!entry) {
            if (errno)
                return -1;
            break;
        }
        const char *name = entry->d_name;
        if (!strcmp(name, ".") || !strcmp(name, "..")) {
            if (++dots > 2)
                return -1;
            continue;
        }
        uint64_t fd;
        size_t n = strlen(name);
        if (used == limit || n >= sizeof(names[0]) ||
            decimal(name, n, &fd) || fd > INT32_MAX)
            return -1;
        unsigned at = used;
        while (at && strcmp(name, names[at-1]) < 0)
            --at;
        if (at && !strcmp(name, names[at-1]))
            return -1;
        if (at != used)
            memmove(names[at+1], names[at], (used-at) * sizeof(names[0]));
        memcpy(names[at], name, n + 1);
        ++used;
    }
    for (unsigned i = 0; i < used; ++i) {
        ++count->examined;
        int found = match(dirfd(stream), names[i], target, count);
        if (found < 0)
            return -1;
        if (!found)
            continue;
        if (match(dirfd(stream), names[i], target, count) != 1)
            return -1;
        count->confirmed = 1;
        return 0;
    }
    return -1;
}

static int scan(int dir, const char *target, unsigned limit,
                struct listener_fd_counts *count)
{
    int links = dir_at(dir, "fd");
    if (links < 0)
        return -1;
    DIR *stream = fdopendir(links);
    if (!stream) {
        close(links);
        return -1;
    }
    int rc = inspect(stream, target, limit, count);
    return closedir(stream) ? -1 : rc;
}

int listener_fd_check(int procfd, uint32_t pid, uint64_t start, uint64_t inode,
                      unsigned limit, struct listener_fd_counts *out)
{
    if (!out)
        return -1;
    *out = (struct listener_fd_counts){0};
    if (procfd < 0 || pid <= 1 || pid > 4194304 || !start || !inode ||
        !limit || limit > LISTENER_FD_LIMIT)
        return -1;
    char name[16], target[32];
    int a = snprintf(name, sizeof name, "%" PRIu32, pid);
    int b = snprintf(target, sizeof target, "socket:[%" PRIu64 "]", inode);
    if (a <= 0 || (size_t)a >= sizeof name || b <= 0 || (size_t)b >= sizeof target)
        return -1;

    int held = dir_at(procfd, name);
    if (held < 0)
        return -1;
    int rc = -1;
    struct stat old, fresh;
    if (!fstat(held, &old) && !identity(held, name, start, out) &&
        !scan(held, target, limit, out)) {
        int now = dir_at(procfd, name);
        if (now >= 0) {
            if (!fstat(now, &fresh) && old.st_dev == fresh.st_dev &&
                old.st_ino == fresh.st_ino && !identity(now, name, start, out))
                rc = 0;
            if (close(now))
                rc = -1;
        }
    }
    return close(held) ? -1 : rc;
}
