/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Temporary diagnostic. Emit only the fields used by the existing verifier. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "../fd/listener_fd.h"
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#ifndef LISTENER_ONLY
#include "worker.h"
#endif

#define RO (O_CLOEXEC | O_RDONLY | O_NOFOLLOW | O_NONBLOCK)

static bool positive(const char *s, uint64_t *n)
{
    if (!s || *s == '0' || !*s)
        return false;
    *n = 0;
    for (; *s; ++s) {
        unsigned digit = (unsigned char)*s - (unsigned)'0';
        if (digit > 9 || *n > (UINT64_MAX - digit) / 10)
            return false;
        *n = 10 * *n + digit;
    }
    return true;
}

static bool approved(const char *path, bool managed)
{
#ifdef CENSUS_TEST
    (void)managed;
    return path[0] == '/' && strlen(path) < 256;
#else
    if (managed)
        return !strcmp(path, "/usr/libexec/revival/samba-s1/smbd");
    static const char prefix[] = "/run/revival-idle.";
    if (strncmp(path, prefix, sizeof prefix - 1))
        return false;
    path += sizeof prefix - 1;
    for (int i = 0; i < 6; i++)
        if (!path[i] || !strchr("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz", path[i]))
            return false;
    return !strcmp(path + 6, "/samba/revival-lab-smb");
#endif
}

static bool start_time(int dir, const char *name, uint64_t *start)
{
    int fd = openat(dir, "stat", RO);
    if (fd < 0)
        return false;
    char data[4096], extra;
    ssize_t n = read(fd, data, sizeof data);
    bool ok = n > 0 && (size_t)n < sizeof data && data[n-1] == '\n' &&
              !memchr(data, 0, n) && !memchr(data, '\n', n-1) && read(fd, &extra, 1) == 0;
    if (close(fd) || !ok)
        return false;
    data[n-1] = 0;
    size_t len = strlen(name);
    if (strncmp(data, name, len) || strncmp(data + len, " (", 2))
        return false;
    char *s = strrchr(data, ')');
    if (!s || s[1] != ' ')
        return false;
    s += 2;
    for (int i = 3; i < 22; i++) {
        char *end = strchr(s, ' ');
        if (!end || end == s)
            return false;
        s = end + 1;
    }
    char *end = strchr(s, ' ');
    if (!end)
        return false;
    *end = 0;
    return positive(s, start);
}

/* Exact unique address in /proc/net/tcp. net is the kernel's self/net link. */
static bool tcp_inode(int proc, const char *addr, uint64_t *inode)
{
    int fd = openat(proc, "net/tcp", RO);
    if (fd < 0)
        return false;
    FILE *stream = fdopen(fd, "r");
    if (!stream) {
        close(fd);
        return false;
    }
    char line[2048];
    unsigned count = 0;
    bool found = false;
    while (fgets(line, sizeof line, stream)) {
        if (++count > 4096 || !strchr(line, '\n'))
            goto invalid;
        char *s = line;
        for (int col = 1; col <= 10; col++) {
            s += strspn(s, " \t\n");
            if (!*s) {
                if (col > 4)
                    goto invalid;
                break;
            }
            char *field = strsep(&s, " \t\n");
            if ((col == 2 && strcmp(field, addr)) || (col == 4 && strcmp(field, "0A")))
                break;
            if (col == 10) {
                if (found || !positive(field, inode))
                    goto invalid;
                found = true;
            }
        }
    }
    if (!feof(stream) || ferror(stream))
        goto invalid;
    return fclose(stream) == 0 && found;
invalid:
    fclose(stream);
    return false;
}

static bool same_image(int dir, const char *exe)
{
    char link[256];
    ssize_t n = readlinkat(dir, "exe", link, sizeof link);
    return n > 0 && (size_t)n == strlen(exe) && !memcmp(link, exe, n);
}

static bool listener(int proc, const char *name, uint32_t pid, const char *address, const char *exe)
{
    if (strlen(address) != 13 || strspn(address, "0123456789ABCDEF") != 8 ||
        (strcmp(address+8, ":01BD") && strcmp(address+8, ":05A5")) ||
        !approved(exe, !strcmp(address+8, ":01BD")))
        return false;
    int dir = openat(proc, name, RO | O_DIRECTORY);
    if (dir < 0)
        return false;
    struct stat before, after;
    uint64_t start, again, inode = 0;
    struct listener_fd_counts counts;
    bool ok = !fstat(dir, &before) && start_time(dir, name, &start) &&
              tcp_inode(proc, address, &inode) && same_image(dir, exe) &&
              listener_fd_check(proc, pid, start, inode, LISTENER_FD_LIMIT, &counts) == 0;
    if (ok) {
        int now = openat(proc, name, RO | O_DIRECTORY);
        ok = now >= 0 && !fstat(now, &after) && before.st_dev == after.st_dev &&
             before.st_ino == after.st_ino && start_time(now, name, &again) &&
             start == again && same_image(now, exe);
        if (now >= 0 && close(now))
            ok = false;
    }
    if (close(dir) || !ok)
        return false;
    return printf("%s:%" PRIu64 ":%" PRIu64 "\n", name, start, inode) > 0;
}

int main(int argc, char **argv)
{
    uint64_t pid;
    if (argc != 5 || !positive(argv[2], &pid) || pid <= 1 || pid > 4194304)
        return 1;
#ifdef CENSUS_TEST
    const char *root = getenv("CENSUS_PROC");
    if (!root || root[0] != '/')
        return 1;
#else
    const char *root = "/proc";
#endif
    int proc = open(root, RO | O_DIRECTORY);
    if (proc < 0)
        return 1;
    bool ok = false;
    if (!strcmp(argv[1], "listener"))
        ok = listener(proc, argv[2], (uint32_t)pid, argv[3], argv[4]);
#ifndef LISTENER_ONLY
    uint64_t start;
    if (!strcmp(argv[1], "fds") && positive(argv[3], &start) && approved(argv[4], false))
        ok = !census_fds(proc, (uint32_t)pid, start, argv[4]);
#endif
    return close(proc) || !ok || fflush(stdout) || ferror(stdout);
}
