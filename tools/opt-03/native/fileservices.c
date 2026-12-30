// SPDX-License-Identifier: GPL-3.0-or-later
/* Positive-only proof of the healthy recover branch on the pinned RO image.
 * The caller owns check.lock and all admission and intent checks. Failure,
 * contention or ambiguity always returns to the original timed wrapper. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#ifndef _FILE_OFFSET_BITS
#define _FILE_OFFSET_BITS 64
#endif
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef SN_ROOT
#define SN_ROOT ""
#endif

int healthy_smb(void);
int healthy_nfs(void);

struct held {
    int fd;
    const char *path;
    struct stat st;
};

struct proof {
    /* directory, service lock, intent, interface, owner/address, up to 2 PIDs */
    struct held files[7];
    size_t count;
};

static bool trusted(const struct stat *st, bool directory)
{
    uid_t owner = sizeof(SN_ROOT) == 1 ? 0 : geteuid();
    return st->st_uid == owner && !(st->st_mode & 0022) &&
           (directory ? S_ISDIR(st->st_mode) : S_ISREG(st->st_mode) && st->st_nlink == 1);
}

static bool unchanged(const struct held *h)
{
    struct stat st;
    return lstat(h->path, &st) == 0 &&
           st.st_dev == h->st.st_dev && st.st_ino == h->st.st_ino &&
           st.st_mode == h->st.st_mode && st.st_size == h->st.st_size &&
           st.st_ctim.tv_sec == h->st.st_ctim.tv_sec &&
           st.st_ctim.tv_nsec == h->st.st_ctim.tv_nsec;
}

static int hold(struct proof *p, const char *path, int flags)
{
    if (p->count >= sizeof(p->files) / sizeof(p->files[0])) return -1;
    struct held *h = &p->files[p->count];
    h->path = path;
    struct stat before;
    bool dir = (flags & O_DIRECTORY) != 0;
    if (lstat(path, &before) || !trusted(&before, dir)) return -1;
    int fd = open(path, flags | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return -1;
    h->fd = fd;
    p->count++;
    if (fstat(fd, &h->st) || !trusted(&h->st, dir) ||
        before.st_dev != h->st.st_dev || before.st_ino != h->st.st_ino)
        return -1;
    return fd;
}

/* Require exactly one short LF-terminated record, including pidfiles. */
static bool line(int fd, char *buf, size_t size)
{
    char extra;
    if (fd < 0) return false;
    ssize_t n = read(fd, buf, size);
    if (n <= 1 || (size_t)n == size || buf[n-1] != '\n' ||
        memchr(buf, 0, n) || memchr(buf, '\n', n-1) || read(fd, &extra, 1) != 0)
        return false;
    buf[n-1] = 0;
    return true;
}

static bool number(const char *text, int *out)
{
    if (*text < '1' || *text > '9') return false;
    int value = 0;
    while (*text) {
        if (*text < '0' || *text > '9' || value > 419430) return false;
        value = value * 10 + (*text++ - '0');
    }
    if (value > 4194304) return false;
    *out = value;
    return true;
}

static bool address(const char *s)
{
    struct in_addr addr;
    if (inet_pton(AF_INET, s, &addr) != 1) return false;
    unsigned long ip = ntohl(addr.s_addr);
    return (ip >> 24) > 0 && (ip >> 24) < 224 && (ip >> 24) != 127 &&
           (ip >> 16) != 0xa9fe;
}

static bool clear_lan(void)
{
    static const char *const paths[] = {
        SN_ROOT "/run/revival-network-edit/pending",
        SN_ROOT "/run/revival-supervision/maintenance",
        SN_ROOT "/run/revival-supervision/shutdown"
    };
    struct stat st;
    for (size_t i = 0; i < sizeof(paths) / sizeof(paths[0]); ++i)
        if (!lstat(paths[i], &st) || errno != ENOENT) return false;
    return true;
}

/* BusyBox -K -t -x accepts the literal /proc/PID/exe path. Do not rely
 * on its alternative argv[0] match when the object identity differs. */
static bool pid_owner(struct proof *p, const char *pidfile, const char *expected)
{
    char buf[24], proc[sizeof(SN_ROOT) + 32], exe[sizeof(SN_ROOT) + 96];
    int pid;
    if (!line(hold(p, pidfile, O_RDONLY), buf, sizeof(buf)) || !number(buf, &pid) || pid == 1)
        return false;
    int n = snprintf(proc, sizeof(proc), SN_ROOT "/proc/%d/exe", pid);
    if (n < 0 || (size_t)n >= sizeof(proc)) return false;
    ssize_t len = readlink(proc, exe, sizeof(exe));
    if (len <= 0 || (size_t)len >= sizeof(exe)) return false;
    exe[len] = 0;
    if (expected) {
        if (strcmp(exe, expected)) return false;
    } else if (strcmp(exe, SN_ROOT "/usr/sbin/smbd") &&
               strcmp(exe, SN_ROOT "/usr/libexec/revival/samba-cesa/smbd") &&
               strcmp(exe, SN_ROOT "/usr/libexec/revival/samba-s1/smbd")) return false;
    struct stat a, b;
    return stat(proc, &a) == 0 && lstat(exe, &b) == 0 && S_ISREG(b.st_mode) &&
           a.st_dev == b.st_dev && a.st_ino == b.st_ino && kill(pid, 0) == 0;
}

static bool threads(void)
{
    char buf[32];
    int count;
    int fd = open(SN_ROOT "/proc/fs/nfsd/threads",
                  O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0) return false;
    struct stat st;
    bool ok = !fstat(fd, &st) && S_ISREG(st.st_mode) &&
              line(fd, buf, sizeof(buf)) && number(buf, &count);
    return close(fd) == 0 && ok;
}

#define SMB SN_ROOT "/run/revival-smb"
#define NFS SN_ROOT "/run/revival-nfs-read-only"
static bool inspect(struct proof *p, bool nfs)
{
    char mode[16], lan[64], record[80];
    if (getuid() != geteuid() || (sizeof(SN_ROOT) == 1 && geteuid() != 0) ||
        hold(p, nfs ? NFS : SMB, O_RDONLY | O_DIRECTORY) < 0) return false;
    int lock = hold(p, nfs ? NFS "/lock" : SMB "/lock", O_WRONLY);
    if (lock < 0 || p->files[1].st.st_size != 0 || flock(lock, LOCK_EX | LOCK_NB) ||
        !unchanged(&p->files[1])) return false;
    if (!line(hold(p, nfs ? NFS "/recovery-intent" : SMB "/recovery-intent", O_RDONLY),
              mode, sizeof(mode))) return false;
    bool rw = !strcmp(mode, "read-write");
    if (!rw && strcmp(mode, "read-only")) return false;
    const char *wrapper = nfs ?
        (rw ? SN_ROOT "/usr/sbin/revival-nfs-read-write" : SN_ROOT "/usr/sbin/revival-nfs-read-only") :
        (rw ? SN_ROOT "/usr/sbin/revival-smb-read-write" : SN_ROOT "/usr/sbin/revival-smb-read-only");
    struct stat st;
    if (stat(wrapper, &st) || !S_ISREG(st.st_mode) || access(wrapper, X_OK) || !clear_lan() ||
        !line(hold(p, SN_ROOT "/run/interface", O_RDONLY), lan, sizeof(lan))) return false;
    char *tail = lan, *dev = strsep(&tail, " "), *ip = strsep(&tail, " ");
    if (!ip || !tail || (strcmp(dev, "eth0") && strcmp(dev, "eth1")) ||
        (strcmp(tail, "dhcp") && strcmp(tail, "static")) || !address(ip)) return false;
    if (!nfs)
        return pid_owner(p, SMB "/managed.pid", NULL) &&
               line(hold(p, SMB "/address", O_RDONLY), record, sizeof(record)) &&
               !strcmp(record, ip);

    if (!line(hold(p, NFS "/owner", O_RDONLY), record, sizeof(record))) return false;
    tail = record;
    char *client = strsep(&tail, " "), *bound = strsep(&tail, " ");
    return bound && tail && !strcmp(tail, mode) && !strcmp(bound, ip) &&
           address(client) && threads() &&
           pid_owner(p, NFS "/rpcbind.pid", SN_ROOT "/usr/sbin/rpcbind") &&
           pid_owner(p, NFS "/rpc.mountd.pid", SN_ROOT "/usr/sbin/rpc.mountd");
}

static int healthy(bool nfs)
{
    struct proof p = {0};
    bool ok = inspect(&p, nfs) && clear_lan();
    /* Keep the same open lock description until all sampled paths are checked. */
    for (size_t i = p.count; ok && i; --i) ok = unchanged(&p.files[i-1]);
    while (p.count) if (close(p.files[--p.count].fd) != 0) ok = false;
    return ok;
}

int healthy_smb(void) { return healthy(false); }
int healthy_nfs(void) { return healthy(true); }
