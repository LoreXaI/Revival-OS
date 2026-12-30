/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Read-only positive proof for revival-discovery refresh. A miss always
 * delegates the entire operation, including locking, to the stock script. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#ifndef _FILE_OFFSET_BITS
#define _FILE_OFFSET_BITS 64
#endif
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <net/if.h>
#include <pwd.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef SN_ROOT
#define SN_ROOT ""
#endif
#define SYNTHETIC (sizeof(SN_ROOT) > 1)
#define RUN SN_ROOT "/run/revival-discovery"
#define LOCK RUN "/lock"
#define SMB SN_ROOT "/run/revival-smb/managed.pid"
#define WEB SN_ROOT "/run/revival-observer-service/endpoint"
#define INPUT (O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)

int healthy_discovery(void);

static bool secure(const struct stat *s)
{
    return s->st_uid == (SYNTHETIC ? getuid() : 0) &&
           s->st_gid == (SYNTHETIC ? getgid() : 0) && !(s->st_mode & 07022);
}

static bool directory(const char *path)
{
    struct stat s;
    return !lstat(path, &s) && S_ISDIR(s.st_mode) && secure(&s);
}

static bool identity(const struct stat *a, const struct stat *b)
{
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino;
}

static bool stable(const char *path, const struct stat *s)
{
    struct stat now;
    return !lstat(path, &now) && identity(s, &now) &&
           s->st_size == now.st_size && s->st_mode == now.st_mode &&
           now.st_nlink == 1 && secure(&now) &&
           now.st_mtim.tv_sec == s->st_mtim.tv_sec &&
           now.st_mtim.tv_nsec == s->st_mtim.tv_nsec &&
           now.st_ctim.tv_sec == s->st_ctim.tv_sec &&
           now.st_ctim.tv_nsec == s->st_ctim.tv_nsec;
}

/* Mode zero selects any protected regular record. Only pseudo-files lack
 * a reliable size. Never follow a final symlink in a runtime record. */
static bool content(const char *path, char *buf, size_t cap, mode_t mode,
                    struct stat *saved, bool pseudo)
{
    int fd = open(path, INPUT);
    if (fd < 0) return false;
    struct stat s;
    char extra;
    bool ok = !fstat(fd, &s) && S_ISREG(s.st_mode) &&
              (pseudo || (secure(&s) && s.st_nlink == 1 &&
               (!mode || (s.st_mode & 07777) == mode)));
    ssize_t n = ok ? read(fd, buf, cap) : -1;
    ok = n > 0 && (size_t)n < cap && buf[n-1] == '\n' &&
         !memchr(buf, 0, (size_t)n) && read(fd, &extra, 1) == 0 &&
         (pseudo || (n == s.st_size && stable(path, &s)));
    if (close(fd) || !ok) return false;
    buf[n] = 0;
    if (saved) *saved = s;
    return true;
}

static bool line(const char *path, char *buf, size_t cap, mode_t mode,
                 struct stat *saved, bool pseudo)
{
    if (!content(path, buf, cap, mode, saved, pseudo)) return false;
    char *nl = strchr(buf, '\n');
    if (!nl || nl[1] || nl == buf || strpbrk(buf, "\r\t")) return false;
    *nl = 0;
    return true;
}

struct record {
    const char *path;
    struct stat token;
};

static bool exact(struct record *record, mode_t mode, const char *want)
{
    char actual[512];
    return content(record->path, actual, sizeof(actual), mode, &record->token, false) &&
           !strcmp(actual, want);
}

static bool number(const char *s, long lo, long hi)
{
    if (!s || !*s || *s == '0' || s[strspn(s, "0123456789")]) return false;
    errno = 0;
    long n = strtol(s, NULL, 10);
    return !errno && n >= lo && n <= hi;
}

static bool fields(char *s, char **v, size_t count)
{
    for (size_t i = 0; i < count; ++i) {
        v[i] = strsep(&s, " ");
        if (!v[i] || !v[i][0]) return false;
    }
    return !s;
}

static bool assigned(const char *dev, const char *address, struct in_addr ip)
{
    char buf[32];
    const char *base = !strcmp(dev, "eth0") ?
        SN_ROOT "/sys/class/net/eth0/carrier" : SN_ROOT "/sys/class/net/eth1/carrier";
    if (!line(base, buf, sizeof(buf), 0, NULL, true) || strcmp(buf, "1")) return false;
    if (SYNTHETIC) {
        const char *file = !strcmp(dev, "eth0") ?
            SN_ROOT "/sys/class/net/eth0/ipv4" : SN_ROOT "/sys/class/net/eth1/ipv4";
        return line(file, buf, sizeof(buf), 0, NULL, true) && !strcmp(buf, address);
    }
    /* Prove the primary IPv4 only. Secondary addresses take the slow path. */
    struct ifreq req = {0};
    memcpy(req.ifr_name, dev, 5);
    int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0) return false;
    struct sockaddr_in got;
    bool ok = !ioctl(fd, SIOCGIFADDR, &req);
    memcpy(&got, &req.ifr_addr, sizeof(got));
    return !close(fd) && ok && got.sin_family == AF_INET && got.sin_addr.s_addr == ip.s_addr;
}

static bool local_ipv4(const char *address, struct in_addr *ip)
{
    if (inet_pton(AF_INET, address, ip) != 1) return false;
    unsigned long addr = ntohl(ip->s_addr);
    return addr >> 24 == 10 || addr >> 20 == 0xac1 ||
           addr >> 16 == 0xc0a8 || addr >> 16 == 0xa9fe;
}

static bool hostname_ok(char host[66])
{
    if (!line(SN_ROOT "/proc/sys/kernel/hostname", host, 66, 0, NULL, true)) return false;
    size_t n = strlen(host);
    return n && n <= 63 && host[0] != '-' && host[n-1] != '-' &&
           strspn(host, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-") == n;
}

static FILE *stream(const char *path, struct stat *meta)
{
    int fd = open(path, INPUT);
    if (fd < 0) return NULL;
    struct stat s;
    FILE *f = NULL;
    if (!fstat(fd, &s) && S_ISREG(s.st_mode) && (!meta || secure(&s))) {
        if (meta) *meta = s;
        f = fdopen(fd, "r");
    }
    if (!f) close(fd);
    return f;
}

/* The image uses passwd: files. Use the same UID lookup in a synthetic root
 * without accessing the host's account database. */
static bool web_owner(char uid[32], struct stat *token)
{
    FILE *f = stream(SN_ROOT "/etc/passwd", token);
    if (!f) return false;
    struct passwd entry, *res;
    char buf[1024];
    bool ok = false;
    for (int i = 0; i < 256; i++) {
        if (fgetpwent_r(f, &entry, buf, sizeof(buf), &res) || !res) break;
        if (strcmp(entry.pw_name, "revival-web")) continue;
        if (entry.pw_uid > 0 && entry.pw_uid != (uid_t)-1) {
            int n = snprintf(uid, 32, "%lu", (unsigned long)entry.pw_uid);
            ok = n > 0 && n < 32;
        }
        break;
    }
    ok = ok && !ferror(f);
    return !fclose(f) && ok;
}

static int process(const char *pidfile, struct stat *token, char pid[32])
{
    char path[sizeof(SN_ROOT) + 48];
    if (!line(pidfile, pid, 32, 0, token, false) ||
        !number(pid, 2, INT_MAX)) return -1;
    int n = snprintf(path, sizeof(path), SN_ROOT "/proc/%s", pid);
    if (n <= 0 || (size_t)n >= sizeof(path)) return -1;
    return open(path, INPUT | O_DIRECTORY);
}

static bool executable(int proc, const char *path)
{
    struct stat exe, bin;
    return !fstatat(proc, "exe", &exe, 0) && S_ISREG(exe.st_mode) &&
           !stat(path, &bin) && identity(&exe, &bin);
}

static bool daemon_live(const char *pidfile, const char *bin)
{
    struct stat token;
    char pid[32];
    int p = process(pidfile, &token, pid);
    if (p < 0) return false;
    bool ok = executable(p, bin) && stable(pidfile, &token);
    return !close(p) && ok;
}

/* Same executable and exact socket ownership as discovery-smb-listening.c.
 * Keep the /proc/PID directory pinned across the shared IPv4 TCP scan. */
static bool samba(int proc)
{
    return executable(proc, SN_ROOT "/usr/libexec/revival/samba-s1/smbd") ||
           executable(proc, SN_ROOT "/usr/libexec/revival/samba-cesa/smbd") ||
           executable(proc, SN_ROOT "/usr/sbin/smbd");
}

static bool owns(int proc, const char *inode)
{
    char expected[64];
    if (!*inode || inode[0] == '0' || inode[strspn(inode, "0123456789")]) return false;
    int len = snprintf(expected, sizeof(expected), "socket:[%s]", inode);
    if (len <= 0 || (size_t)len >= sizeof(expected)) return false;
    int fd = openat(proc, "fd", INPUT | O_DIRECTORY);
    if (fd < 0) return false;
    DIR *dir = fdopendir(fd);
    if (!dir) { close(fd); return false; }
    bool found = false;
    for (int i = 0; i < 1024; i++) {
        struct dirent *entry = readdir(dir);
        if (!entry) break;
        if (entry->d_name[strspn(entry->d_name, "0123456789")]) continue;
        char target[sizeof(expected)];
        ssize_t n = readlinkat(fd, entry->d_name, target, sizeof(target));
        if (n == len && !memcmp(target, expected, (size_t)len)) {
            found = true;
            break;
        }
    }
    return !closedir(dir) && found;
}

static bool listeners(int proc, struct in_addr ip, const char *port, const char *uid)
{
    char smb[16], https[16], buf[1024];
    if (snprintf(smb, sizeof(smb), "%08X:01BD", (unsigned)ip.s_addr) != 13 ||
        snprintf(https, sizeof(https), "%08X:%04X", (unsigned)ip.s_addr,
                 (unsigned)strtoul(port, NULL, 10)) != 13) return false;
    FILE *tcp = stream(SN_ROOT "/proc/net/tcp", NULL);
    if (!tcp) return false;
    bool seen_smb = false, seen_web = false;
    unsigned attempts = 0;
    for (int n = 0; n < 1024 && fgets(buf, sizeof(buf), tcp); n++) {
        if (!strchr(buf, '\n')) break;
        char *save, *v[10];
        v[0] = strtok_r(buf, " \t\n", &save);
        if (!v[0]) break;
        if (!strcmp(v[0], "sl")) continue;
        for (size_t i = 1; i < 10; i++) v[i] = strtok_r(NULL, " \t\n", &save);
        if (!v[9]) break;
        if (strcmp(v[3], "0A")) continue;
        if (!strcmp(v[1], https) && !strcmp(v[7], uid)) seen_web = true;
        if (!seen_smb && !strcmp(v[1], smb)) {
            if (++attempts > 4) break;
            seen_smb = owns(proc, v[9]);
        }
        if (seen_web && seen_smb) break;
    }
    bool ok = seen_web && seen_smb && !ferror(tcp);
    return !fclose(tcp) && ok;
}

static bool published(struct record *record, const char *name, const char *port)
{
    char xml[384];
    int n = snprintf(xml, sizeof(xml),
        "<?xml version=\"1.0\" standalone=\"no\"?>\n"
        "<!DOCTYPE service-group SYSTEM \"avahi-service.dtd\">\n"
        "<service-group>\n"
        "  <name replace-wildcards=\"yes\">%%h</name>\n"
        "  <service><type>_%s._tcp</type><port>%s</port></service>\n"
        "</service-group>\n", name, port);
    return n > 0 && (size_t)n < sizeof(xml) && exact(record, 0644, xml);
}

static bool configuration(struct record *records, const char *dev,
                          const char *address, const char *host)
{
    char text[512];
    int n = snprintf(text, sizeof(text), "%s %s %s\n", dev, address, host);
    if (n <= 0 || (size_t)n >= sizeof(text) || !exact(&records[0], 0, text)) return false;
    n = snprintf(text, sizeof(text),
        "[server]\nhost-name=%s\ndomain-name=local\nuse-ipv4=yes\nuse-ipv6=no\n"
        "allow-interfaces=%s\n\n[wide-area]\nenable-wide-area=no\n\n"
        "[publish]\npublish-addresses=yes\npublish-hinfo=no\npublish-workstation=no\n"
        "publish-aaaa-on-ipv4=no\n\n[reflector]\nenable-reflector=no\n", host, dev);
    return n > 0 && (size_t)n < sizeof(text) && exact(&records[1], 0644, text);
}

static bool ordinary(void)
{
    static const char *const paths[] = {
        SN_ROOT "/run/revival-network-edit/pending",
        SN_ROOT "/run/revival-supervision/maintenance",
        SN_ROOT "/run/revival-supervision/shutdown"
    };
    struct stat st;
    for (size_t i = 0; i < sizeof(paths)/sizeof(paths[0]); i++)
        if (!lstat(paths[i], &st) || errno != ENOENT) return false;
    return true;
}

static bool refresh_unnecessary(void)
{
    char lease[96], endpoint[97], host[66], check[66], uid[32], *iface[3], *web[5];
    struct stat interface_token, endpoint_token, pid_token, owner_token;
    struct record records[] = {
        { .path = RUN "/current" }, { .path = RUN "/avahi.conf" },
        { .path = RUN "/services/smb.service" }, { .path = RUN "/services/https.service" }
    };
    struct in_addr ip;
    if (!line(SN_ROOT "/run/interface", lease, sizeof(lease), 0, &interface_token, false) ||
        !fields(lease, iface, 3) ||
        (strcmp(iface[0], "eth0") && strcmp(iface[0], "eth1")) ||
        (strcmp(iface[2], "dhcp") && strcmp(iface[2], "static") && strcmp(iface[2], "link-local")) ||
        !local_ipv4(iface[1], &ip) || !assigned(iface[0], iface[1], ip) ||
        !hostname_ok(host) || !configuration(records, iface[0], iface[1], host) ||
        !line(WEB, endpoint, sizeof(endpoint), 0644, &endpoint_token, false) ||
        !fields(endpoint, web, 5) || strcmp(web[0], iface[0]) || strcmp(web[1], iface[1]) ||
        !number(web[3], 1024, 65535) || !web_owner(uid, &owner_token) ||
        !published(&records[2], "smb", "445") ||
        !published(&records[3], "https", web[3])) return false;

    char pid[32], again[32];
    int proc = process(SMB, &pid_token, pid);
    if (proc < 0) return false;
    bool ok = samba(proc) && listeners(proc, ip, web[3], uid) && samba(proc) &&
              line(SMB, again, sizeof(again), 0, NULL, false) && !strcmp(pid, again) &&
              stable(SMB, &pid_token);
    if (close(proc) || !ok) return false;
    for (size_t i = 0; i < sizeof(records)/sizeof(records[0]); ++i)
        if (!stable(records[i].path, &records[i].token)) return false;
    return daemon_live(RUN "/wsdd2.pid", SN_ROOT "/usr/sbin/wsdd2") &&
           daemon_live(RUN "/avahi.pid", SN_ROOT "/usr/sbin/avahi-daemon") &&
           stable(SN_ROOT "/etc/passwd", &owner_token) &&
           stable(WEB, &endpoint_token) && stable(SN_ROOT "/run/interface", &interface_token) &&
           hostname_ok(check) && !strcmp(host, check) && assigned(iface[0], iface[1], ip);
}

int healthy_discovery(void)
{
    if ((!SYNTHETIC && (getuid() || geteuid())) ||
        !ordinary() || !directory(RUN) || !directory(RUN "/services") ||
        !directory(SN_ROOT "/run/revival-smb") ||
        !directory(SN_ROOT "/run/revival-observer-service") ||
        access(SN_ROOT "/usr/libexec/revival/discovery-smb-listening", X_OK)) return 0;
    struct stat before;
    if (lstat(LOCK, &before) || !S_ISREG(before.st_mode) ||
        (before.st_mode & 07777) != 0600 || !secure(&before)) return 0;
    int lock = open(LOCK, O_WRONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (lock < 0) return 0;
    struct stat token;
    bool ok = !flock(lock, LOCK_EX | LOCK_NB) && !fstat(lock, &token) &&
              identity(&before, &token) && (token.st_mode & 07777) == 0600 && !token.st_size && secure(&token) &&
              token.st_nlink == 1 && refresh_unnecessary() && ordinary() && stable(LOCK, &token);
    return !close(lock) && ok;
}
