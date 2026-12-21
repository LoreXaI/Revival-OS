/* Compile as a single unit with the listener implementation. */
#include "../fd/listener_fd.c"
#include "worker.h"

enum { LINK_CAP = 4096 };
struct fd_inventory {
    unsigned used;
    char names[LISTENER_FD_LIMIT][11];
};

static int inventory(struct fd_inventory *list, DIR *stream)
{
    list->used = 0;
    unsigned dots = 0;
    for (;;) {
        errno = 0;
        const struct dirent *entry = readdir(stream);
        if (!entry)
            return errno || !list->used ? -1 : 0;
        const char *s = entry->d_name;
        if (!strcmp(s, ".") || !strcmp(s, "..")) {
            if (++dots > 2)
                return -1;
            continue;
        }
        size_t len = strlen(s);
        uint64_t x;
        if (list->used == LISTENER_FD_LIMIT || len >= sizeof list->names[0] ||
            decimal(s, len, &x) || x > INT32_MAX)
            return -1;
        unsigned i = list->used;
        while (i && strcmp(s, list->names[i-1]) < 0)
            --i;
        if (i && !strcmp(s, list->names[i-1]))
            return -1;
        if (i < list->used)
            memmove(list->names[i+1], list->names[i],
                    (list->used-i) * sizeof list->names[0]);
        memcpy(list->names[i], s, len+1);
        ++list->used;
    }
}

static int fd_line(int fd, const char *name, char *line, size_t cap, size_t *used)
{
    char link[LINK_CAP], check[32];
    ssize_t n = readlinkat(fd, name, link, sizeof link);
    if (n <= 0 || (size_t)n == sizeof link)
        return -1;
    if (n < 7 || memcmp(link, "socket:", 7))
        return 0;
    uint64_t inode;
    if (n < 10 || n >= (ssize_t)sizeof check || link[7] != '[' ||
        link[n-1] != ']' || decimal(link+8, (size_t)n-9, &inode) || !inode)
        return -1;
    if (readlinkat(fd, name, check, sizeof check) != n ||
        memcmp(link, check, (size_t)n))
        return -1;
    int m = snprintf(line+*used, cap-*used, " %" PRIu64, inode);
    if (m <= 0 || (size_t)m >= cap-*used)
        return -1;
    *used += (size_t)m;
    return 0;
}

static int collect(int dir, struct fd_inventory *list, char *line, size_t cap, size_t *used)
{
    int fd = dir_at(dir, "fd");
    if (fd < 0)
        return -1;
    DIR *stream = fdopendir(fd);
    if (!stream) {
        close(fd);
        return -1;
    }
    int rc = inventory(list, stream);
    if (!rc && line) {
        int n = snprintf(line, cap, "%u", list->used);
        if (n <= 0 || (size_t)n >= cap)
            rc = -1;
        else
            *used = (size_t)n;
        for (unsigned i = 0; !rc && i < list->used; ++i)
            rc = fd_line(dirfd(stream), list->names[i], line, cap, used);
    }
    return closedir(stream) ? -1 : rc;
}

static int image(int dir, const char *exe, struct stat *info)
{
    char link[LINK_CAP];
    ssize_t n = readlinkat(dir, "exe", link, sizeof link);
    return n > 0 && (size_t)n < sizeof link && (size_t)n == strlen(exe) &&
           !memcmp(link, exe, (size_t)n) && !fstatat(dir, "exe", info, 0) &&
           S_ISREG(info->st_mode) ? 0 : -1;
}

static int same_object(const struct stat *a, const struct stat *b)
{
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino;
}

int census_fds(int procfd, uint32_t pid, uint64_t start, const char *exe)
{
    if (procfd < 0 || pid <= 1 || pid > 4194304 || !start || !exe ||
        exe[0] != '/' || strnlen(exe, LINK_CAP) == LINK_CAP)
        return -1;
    char name[16], line[6 + 21 * LISTENER_FD_LIMIT];
    int n = snprintf(name, sizeof name, "%" PRIu32, pid);
    if (n <= 0 || (size_t)n >= sizeof name)
        return -1;
    int held = dir_at(procfd, name);
    if (held < 0)
        return -1;
    struct fd_inventory a, b;
    struct stat pid1, pid2, exe1, exe2;
    struct listener_fd_counts checks = {0};
    size_t used = 0;
    int rc = -1;
    if (!fstat(held, &pid1) && !identity(held, name, start, &checks) &&
        !image(held, exe, &exe1) &&
        !collect(held, &a, line, sizeof line, &used) &&
        !collect(held, &b, NULL, 0, NULL) && a.used == b.used) {
        for (unsigned i = 0; i < a.used; ++i)
            if (strcmp(a.names[i], b.names[i]))
                goto done;
        int now = dir_at(procfd, name);
        if (now >= 0) {
            if (!fstat(now, &pid2) && same_object(&pid1, &pid2) &&
                !image(now, exe, &exe2) && same_object(&exe1, &exe2) &&
                !identity(now, name, start, &checks))
                rc = 0;
            if (close(now))
                rc = -1;
        }
    }
done:
    if (close(held) || rc || used >= sizeof line)
        return -1;
    line[used++] = '\n';
    return write(STDOUT_FILENO, line, used) == (ssize_t)used ? 0 : -1;
}
