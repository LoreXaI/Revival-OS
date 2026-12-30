// SPDX-License-Identifier: GPL-3.0-or-later
/* N256 recover only. A positive result is a no-op, not a readiness probe.
 * Caller owns the check lock, regular admission, deadline and fallback. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#ifndef _FILE_OFFSET_BITS
#define _FILE_OFFSET_BITS 64
#endif

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef SN_ROOT
#define SN_ROOT ""
#endif

#define RT SN_ROOT "/run/revival-rtorrent"
#define OBS SN_ROOT "/run/revival-observer-service"
#define STATE SN_ROOT "/var/lib/revival-state"
#define SUP SN_ROOT "/run/revival-supervision"

extern int sn_storage_same(void);
int healthy_rtorrent(void);
int healthy_observer(void);

static int absent(const char *path)
{
    struct stat s;
    return lstat(path, &s) < 0 && errno == ENOENT;
}

static int owner(const struct stat *s)
{
    /* A synthetic, nonempty root belongs to the account running the replay. */
    return sizeof(SN_ROOT) == 1 ? (!s->st_uid && !s->st_gid) :
           s->st_uid == geteuid() && s->st_gid == getegid();
}

static int file(const struct stat *s, mode_t mode)
{
    return S_ISREG(s->st_mode) && (s->st_mode & 07777) == mode &&
           owner(s) && s->st_nlink == 1;
}

static int bound(int fd, const char *path)
{
    struct stat s, p;
    return !fstat(fd, &s) && !lstat(path, &p) &&
           s.st_dev == p.st_dev && s.st_ino == p.st_ino;
}

/* Neither create nor truncate. The only expected contents are zero bytes. */
static int lock_file(const char *path, int held)
{
    struct stat s;
    if (lstat(path, &s) || !file(&s, 0600) || s.st_size)
        return -1;
    int fd = open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return -1;
    int rc = flock(fd, LOCK_EX | LOCK_NB);
    if ((held ? (rc < 0 && errno == EWOULDBLOCK) : (rc == 0)) &&
        !fstat(fd, &s) && file(&s, 0600) && !s.st_size && bound(fd, path))
        return fd;
    close(fd);
    return -1;
}

/* Reject partial reads, NUL, trailing data and non-regular objects. Procfs
 * stat files report size zero; use the complete record returned by read. */
static int line(const char *path, char *buf, size_t cap, int proc)
{
    struct stat s;
    if (lstat(path, &s) || !S_ISREG(s.st_mode) ||
        (!proc && (!file(&s, 0600) || s.st_size <= 0 || s.st_size >= (off_t)cap)))
        return 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return 0;
    char extra;
    ssize_t n = read(fd, buf, cap);
    int ok = n > 1 && n < (ssize_t)cap && buf[n-1] == '\n' &&
             !memchr(buf, '\0', (size_t)n) && !memchr(buf, '\n', (size_t)n-1) &&
             read(fd, &extra, 1) == 0 && bound(fd, path) &&
             !fstat(fd, &s) && S_ISREG(s.st_mode) &&
             (proc || (file(&s, 0600) && s.st_size == n));
    if (ok)
        buf[n-1] = 0;
    return close(fd) == 0 && ok;
}

static int managed(const char *path)
{
    char intent[16];
    return line(path, intent, sizeof(intent), 0) && !strcmp(intent, "managed");
}

static int admissible(const char *runtime, int rt)
{
    struct stat s;
    if ((sizeof(SN_ROOT) == 1 && geteuid()) || !absent(SUP "/maintenance") || !absent(SUP "/shutdown") ||
        lstat(runtime, &s) || !S_ISDIR(s.st_mode) || !owner(&s))
        return 0;
    mode_t mode = s.st_mode & 07777;
    if (!rt)
        return mode == 0700 || mode == 0755;
    /* As in recover, do not read persistent policy or touch data mounts. */
    return mode == 0711 && absent(STATE "/storage-layout-hold") &&
           !lstat(STATE "/rtorrent-autostart", &s) && file(&s, 0600) && s.st_size == 7;
}

static int executable(const char *path, struct stat *s)
{
    return !lstat(path, s) && S_ISREG(s->st_mode) && owner(s) &&
           !(s->st_mode & 0022) && !access(path, X_OK);
}

static int rt_command(void)
{
    static const char target[] = "/usr/sbin/revival-rtorrent";
    char link[sizeof(target)];
    struct stat s;
    ssize_t n = readlink(SN_ROOT "/etc/init.d/S53revival-rtorrent", link, sizeof(link));
    return n == (ssize_t)sizeof(target)-1 && !memcmp(link, target, sizeof(target)-1) &&
           executable(SN_ROOT "/usr/sbin/revival-rtorrent", &s);
}

static int decimal(const char *p)
{
    return *p && (!(*p == '0' && p[1])) && !p[strspn(p, "0123456789")];
}

static int pid_ok(const char *p)
{
    if (!decimal(p) || strlen(p) > 7)
        return 0;
    unsigned long pid = strtoul(p, NULL, 10);
    return pid > 1 && pid <= 4194304;
}

static int process(const char *pid, const char *generation, const char *parent)
{
    char path[sizeof(SN_ROOT) + 32], buf[1024];
    struct stat exe, target;
    if (!pid_ok(pid) || !decimal(generation) || *generation == '0')
        return 0;
    if (parent) {
        snprintf(path, sizeof(path), SN_ROOT "/proc/%s/exe", pid);
        if (!executable(SN_ROOT "/usr/bin/rtorrent", &target) || stat(path, &exe) ||
            target.st_dev != exe.st_dev || target.st_ino != exe.st_ino)
            return 0;
    }
    snprintf(path, sizeof(path), SN_ROOT "/proc/%s/stat", pid);
    if (!line(path, buf, sizeof(buf), 1))
        return 0;
    char *rest = strrchr(buf, ')');
    if (!rest || rest[1] != ' ' || strncmp(buf, pid, strlen(pid)) ||
        strncmp(buf + strlen(pid), " (", 2))
        return 0;
    rest += 2;
    /* proc_start uses field 20 after the final ') ', i.e. starttime.
     * Reject inputs that would invite shell splitting or pathname expansion. */
    if (strpbrk(rest, "\t*?["))
        return 0;
    for (unsigned field = 3; field <= 22; field++) {
        char *value = strsep(&rest, " ");
        if (!value || !*value)
            return 0;
        if (field == 3) {
            if (value[1] || !strchr("RSD", *value))
                return 0;
        } else if (!decimal(value + (*value == '-'))) {
            return 0;
        }
        if (field == 4 && parent && strcmp(parent, value))
            return 0;
        if (field == 22)
            return !strcmp(value, generation);
    }
    return 0;
}

static int owned_pair(void)
{
    char record[128], again[128], fields[128], *col[6], *rest = fields;
    if (!line(RT "/managed.pid", record, sizeof(record), 0))
        return 0;
    strcpy(fields, record);
    unsigned n = 0;
    while (rest && n < 6)
        col[n++] = strsep(&rest, " ");
    if (rest || (n != 4 && n != 6) || !strcmp(col[0], col[2]))
        return 0;
    if (n == 6) {
        struct in_addr addr;
        if (inet_pton(AF_INET, col[4], &addr) != 1 || !decimal(col[5]) || strlen(col[5]) > 5)
            return 0;
        unsigned long port = strtoul(col[5], NULL, 10);
        if (port < 1024 || port > 65535)
            return 0;
    }
    /* The wrapper only requires supervisor identity. Restrict the shortcut
     * further to a settled client. No listener, jail or RAID data traversal. */
    return process(col[2], col[3], col[0]) &&
           line(RT "/managed.pid", again, sizeof(again), 0) && !strcmp(record, again) &&
           process(col[0], col[1], NULL);
}

int healthy_rtorrent(void)
{
    if (!admissible(RT, 1) || !rt_command())
        return 0;
    int fd = lock_file(RT "/manage.lock", 0);
    if (fd < 0)
        return 0;
    int ok = managed(RT "/recovery-intent") && sn_storage_same() == 1 &&
             owned_pair() && managed(RT "/recovery-intent") &&
             bound(fd, RT "/manage.lock") && admissible(RT, 1);
    return close(fd) == 0 && ok;
}

int healthy_observer(void)
{
    struct stat s;
    if (!admissible(OBS, 0) || !executable(SN_ROOT "/etc/init.d/S55revival-observer", &s))
        return 0;
    int fd = lock_file(OBS "/manage.lock", 0);
    if (fd < 0)
        return 0;
    int worker = managed(OBS "/recovery-intent") ? lock_file(OBS "/worker.lock", 1) : -1;
    int ok = worker >= 0 && close(worker) == 0 && managed(OBS "/recovery-intent") &&
             bound(fd, OBS "/manage.lock") &&
             admissible(OBS, 0);
    return close(fd) == 0 && ok;
}
