/* SPDX-License-Identifier: GPL-3.0-or-later
 * Read-only fast path after revival-observer-auto has published its endpoint.
 * Only an unchanged local identity is eligible. The shell still owns the
 * listener, all writes, trial/import handling, retries and recovery.
 */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <limits.h>
#include <openssl/evp.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#ifdef WEB_WATCH_FIXTURE
#define ROOT "."
#define OWNER getuid()
#define GROUP getgid()
#else
#define ROOT ""
#define OWNER 0
#define GROUP 0
#endif
#define STATE ROOT "/var/lib/revival-state/observer"
#define RUN ROOT "/run/revival-observer-service"
#define READ_FLAGS (O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)

/* GONE means never signal that PID. UNAVAILABLE precedes the first sleep.
 * RETRY follows a sleep and asks for a full shell sample without delay. */
enum { GONE = 3, UNAVAILABLE = 74, RETRY = 75, CERT_LIMIT = 65536 };
struct expected {
    const char *child, *device, *address, *network, *label, *port, *bind, *alias, *digest, *uid;
};

static bool integer(const char *s, unsigned limit, unsigned *out)
{
    if (!*s || (*s == '0' && s[1])) return false;
    unsigned n = 0;
    for (; *s; s++) {
        unsigned digit = (unsigned char)*s - '0';
        if (digit > 9 || n > (limit - digit) / 10) return false;
        n = n * 10 + digit;
    }
    *out = n;
    return true;
}

static bool regular(const struct stat *s)
{
    return s->st_mode == (S_IFREG | 0600) && s->st_uid == OWNER &&
           s->st_gid == GROUP && s->st_nlink == 1;
}

static bool same(const struct stat *a, const struct stat *b)
{
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino &&
           a->st_mode == b->st_mode && a->st_uid == b->st_uid && a->st_gid == b->st_gid &&
           a->st_nlink == b->st_nlink && a->st_size == b->st_size &&
           a->st_mtim.tv_sec == b->st_mtim.tv_sec && a->st_mtim.tv_nsec == b->st_mtim.tv_nsec &&
           a->st_ctim.tv_sec == b->st_ctim.tv_sec && a->st_ctim.tv_nsec == b->st_ctim.tv_nsec;
}

/* Require exactly one complete, bounded LF-terminated line. */
static bool line(const char *path, char *buf, size_t cap, bool private)
{
    int fd = open(path, READ_FLAGS);
    if (fd < 0) return false;
    struct stat s, end;
    char extra;
    ssize_t n = -1;
    if (!private || (!fstat(fd, &s) && regular(&s))) n = read(fd, buf, cap);
    bool ok = n > 0 && (size_t)n < cap && buf[n-1] == '\n' &&
              !memchr(buf, 0, n) && !memchr(buf, '\n', n-1) && read(fd, &extra, 1) == 0 &&
              (!private || (s.st_size == n && !lstat(path, &end) && same(&s, &end)));
    if (close(fd) || !ok) return false;
    buf[n-1] = 0;
    return true;
}

/* Equivalent to the unique matching IPv4 prefix from "network-native current". */
static bool mask_for(const struct expected *e, uint32_t *mask)
{
#ifdef WEB_WATCH_FIXTURE
    char buf[64]; struct in_addr value;
    (void)e;
    if (!line(ROOT "/mask", buf, sizeof(buf), false) ||
        inet_pton(AF_INET, buf, &value) != 1) return false;
    *mask = ntohl(value.s_addr);
    return true;
#else
    struct ifaddrs *list;
    struct in_addr target;
    if (inet_pton(AF_INET, e->address, &target) != 1 || getifaddrs(&list)) return false;
    unsigned matches = 0;
    for (struct ifaddrs *p = list; p; p = p->ifa_next) {
        if (!p->ifa_addr || p->ifa_addr->sa_family != AF_INET ||
            strcmp(p->ifa_name, e->device) ||
            ((struct sockaddr_in *)p->ifa_addr)->sin_addr.s_addr != target.s_addr) continue;
        if (!p->ifa_netmask || p->ifa_netmask->sa_family != AF_INET) {
            freeifaddrs(list);
            return false;
        }
        *mask = ntohl(((struct sockaddr_in *)p->ifa_netmask)->sin_addr.s_addr);
        matches++;
    }
    freeifaddrs(list);
    return matches == 1;
#endif
}

static bool lan(const struct expected *e)
{
    char buf[128], path[64], network[32], ip[INET_ADDRSTRLEN];
    struct in_addr a;
    if ((strcmp(e->device, "eth0") && strcmp(e->device, "eth1")) ||
        inet_pton(AF_INET, e->address, &a) != 1 ||
        !line(ROOT "/run/interface", buf, sizeof(buf), true)) return false;
    char *next = buf, *dev = strsep(&next, " "), *addr = strsep(&next, " ");
    if (!addr || !next || strcmp(dev, e->device) || strcmp(addr, e->address)) return false;
    uint32_t mask = 0, value = ntohl(a.s_addr);
    if (!mask_for(e, &mask) || !mask || (~mask & (~mask + 1))) return false;
    unsigned bits = (unsigned)__builtin_popcount(mask);
    if (!strcmp(next, "link-local")) {
        if (bits != 16 || value < 0xa9fe0100 || value >= 0xa9feff00) return false;
    } else {
        if (strcmp(next, "dhcp") && strcmp(next, "static")) return false;
        if (!((value >> 24 == 10 && bits >= 8) ||
              (value >> 20 == 0xac1 && bits >= 12) ||
              (value >> 16 == 0xc0a8 && bits >= 16))) return false;
    }
    a.s_addr = htonl(value & mask);
    if (!inet_ntop(AF_INET, &a, ip, sizeof(ip))) return false;
    snprintf(network, sizeof(network), "%s/%u", ip, bits);
    snprintf(path, sizeof(path), ROOT "/sys/class/net/%s/carrier", e->device);
    return !strcmp(network, e->network) && line(path, buf, sizeof(buf), false) &&
           !strcmp(buf, "1") && line(ROOT "/proc/sys/kernel/hostname", buf, sizeof(buf), false) &&
           !strcmp(buf, e->label);
}

/* Cover the same paths as observer_stamp, including absence. Trial and
 * imported identity handling always go through the full policy. */
static const char *const paths[] = {
    STATE, RUN, STATE "/native",
    STATE "/auto-port", STATE "/hostname", STATE "/server.crt", STATE "/native-bundle.pem",
    STATE "/native/auto-port", STATE "/native/hostname", STATE "/native/server.crt",
    STATE "/native/native-bundle.pem", RUN "/listener-trial", RUN "/tls-trial",
    RUN "/tls-candidate.pem"
};
enum { PATHS = sizeof(paths) / sizeof(paths[0]) };
struct stamp { struct stat st[PATHS]; bool present[PATHS]; };

static bool snapshot(struct stamp *s)
{
    for (size_t i = 0; i < PATHS; ++i) {
        s->present[i] = lstat(paths[i], &s->st[i]) == 0;
        if (!s->present[i] && errno != ENOENT) return false;
    }
    return true;
}

static bool dir(const struct stat *s)
{
    return s->st_mode == (S_IFDIR | 0700) && s->st_uid == OWNER && s->st_gid == GROUP;
}

static bool fingerprint(const char *path, const struct stat *expected, const char *digest)
{
    if (expected->st_size < 1 || expected->st_size > CERT_LIMIT) return false;
    int fd = open(path, READ_FLAGS);
    if (fd < 0) return false;
    struct stat s;
    unsigned char buf[4096], sum[EVP_MAX_MD_SIZE];
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    bool ok = ctx && !fstat(fd, &s) && same(&s, expected) &&
              EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) == 1;
    off_t read_count = 0;
    while (ok) {
        ssize_t n = read(fd, buf, sizeof(buf));
        if (!n) break;
        if (n < 0 || (read_count += n) > expected->st_size ||
            EVP_DigestUpdate(ctx, buf, (size_t)n) != 1) ok = false;
    }
    unsigned len;
    ok = ok && read_count == expected->st_size && !fstat(fd, &s) && same(&s, expected) &&
         EVP_DigestFinal_ex(ctx, sum, &len) == 1 && len == 32;
    EVP_MD_CTX_free(ctx);
    if (close(fd) || !ok || strlen(digest) != 64) return false;
    static const char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < 32; ++i)
        if (digest[2*i] != digits[sum[i] >> 4] || digest[2*i+1] != digits[sum[i] & 15])
            return false;
    return true;
}

static bool clock_ready(void)
{
    char buf[128];
    if (!line(ROOT "/proc/uptime", buf, sizeof(buf), false)) return false;
    size_t digits = strspn(buf, "0123456789");
    return digits && buf[digits] == '.';
}

static bool identity(const struct expected *e)
{
    struct stamp a, b;
    char buf[128], saved[32];
    unsigned port;
    if (!snapshot(&a) || !a.present[0] || !dir(&a.st[0]) ||
        !a.present[1] || !S_ISDIR(a.st[1].st_mode) ||
        (a.present[2] && !dir(&a.st[2])) ||
        !clock_ready() || a.present[11] || a.present[12] || a.present[13]) return false;
    unsigned i = a.present[2] ? 7 : 3;
    if (a.present[i+3] || !a.present[i] || !a.present[i+1] || !a.present[i+2] ||
        !regular(&a.st[i+2]) ||
        !line(paths[i], buf, sizeof(buf), true) ||
        !integer(e->port, 65535, &port) || port < 1024 ||
        (strcmp(e->bind, "auto") && strcmp(e->bind, e->device) &&
         strcmp(e->bind, e->address))) return false;
    snprintf(saved, sizeof(saved), "%u %s", port, e->bind);
    if (strcmp(buf, saved) && (strcmp(e->bind, "auto") || strcmp(buf, e->port))) return false;
    if (!line(paths[i+1], buf, sizeof(buf), true) || strcmp(buf, e->alias) ||
        !fingerprint(paths[i+2], &a.st[i+2], e->digest) || !snapshot(&b)) return false;
    for (size_t j = 0; j < PATHS; ++j)
        if (a.present[j] != b.present[j] || (a.present[j] && !same(&a.st[j], &b.st[j])))
            return false;
    return true;
}

/* The same IPv4 endpoint, LISTEN state and UID as listener_ready(). */
static bool listener(const struct expected *e)
{
    struct in_addr a;
    unsigned port, uid;
    if (inet_pton(AF_INET, e->address, &a) != 1 || !integer(e->port, 65535, &port) ||
        !integer(e->uid, UINT_MAX, &uid) || !uid) return false;
    char endpoint[16], row[1024];
    snprintf(endpoint, sizeof(endpoint), "%08X:%04X", (unsigned)a.s_addr, port);
    FILE *f = fopen(ROOT "/proc/net/tcp", "re");
    if (!f) return false;
    bool ok = false;
    for (unsigned j = 0; j < 4096 && fgets(row, sizeof(row), f); ++j) {
        if (!strchr(row, '\n')) break;
        char *save, *field = strtok_r(row, " \t\n", &save);
        for (int i = 1; field && i < 8; ++i) {
            field = strtok_r(NULL, " \t\n", &save);
            if (!field || (i == 1 && strcmp(field, endpoint)) ||
                (i == 3 && strcmp(field, "0A"))) break;
            if (i == 7 && !strcmp(field, e->uid)) ok = true;
        }
        if (ok) break;
    }
    return fclose(f) == 0 && ok;
}

/* The observed process must remain the shell's original child. */
static int child_status(const struct expected *e, pid_t parent, unsigned long long *start)
{
    unsigned pid;
    char path[64], buf[2048];
    if (!integer(e->child, INT_MAX, &pid) || pid <= 1) return RETRY;
    snprintf(path, sizeof(path), ROOT "/proc/%u/stat", pid);
#ifndef WEB_WATCH_FIXTURE
    if (kill((pid_t)pid, 0)) return errno == ESRCH ? GONE : RETRY;
#endif
    if (!line(path, buf, sizeof(buf), false)) return RETRY;
    char *r = strrchr(buf, ')');
    if (!r || r[1] != ' ') return RETRY;
    char *save, *s = strtok_r(r+2, " ", &save);
    if (!s || s[1]) return RETRY;
    if (strchr("ZXx", s[0])) return GONE;
    for (int i = 4; i <= 22; ++i) {
        s = strtok_r(NULL, " ", &save);
        if (!s) return RETRY;
        if (i == 4) {
            unsigned ppid;
            if (!integer(s, INT_MAX, &ppid)) return RETRY;
            if (ppid != (unsigned)parent) return GONE;
        }
    }
    char *end;
    errno = 0;
    unsigned long long t = strtoull(s, &end, 10);
    if (errno || *end || !t) return RETRY;
    if (*start && *start != t) return GONE;
    *start = t;
    return 0;
}

#if defined(WEB_WATCH_EVENTS) && !defined(WEB_WATCH_FIXTURE)
#include "web-watch-events.h"
#endif

int main(int argc, char **argv)
{
    if (argc != 11) return RETRY;
    const struct expected e = {argv[1], argv[2], argv[3], argv[4], argv[5],
                               argv[6], argv[7], argv[8], argv[9], argv[10]};
    unsigned long long start = 0;
    pid_t parent = getppid();
    /* exec preserves blocked and ignored signals. Restore TERM before
     * relying on detach or parent death to interrupt the watcher's wait. */
    struct sigaction action = { .sa_handler = SIG_DFL };
    sigset_t term;
    if (sigemptyset(&action.sa_mask) ||
        sigaction(SIGTERM, &action, NULL) || sigemptyset(&term) ||
        sigaddset(&term, SIGTERM) || sigprocmask(SIG_UNBLOCK, &term, NULL))
        return UNAVAILABLE;
#ifdef WEB_WATCH_FIXTURE
    parent = 42;
#else
#ifndef WEB_WATCH_ROUNDS
    /* Already orphaned before prctl: init can own both processes, but it
     * is never the launcher on the installed system. */
    if (parent <= 1) return UNAVAILABLE;
#endif
    if (getuid() || geteuid() || prctl(PR_SET_PDEATHSIG, SIGTERM) || getppid() != parent)
        return UNAVAILABLE;
#endif
    int status = child_status(&e, parent, &start);
    if (status) return status == GONE ? GONE : UNAVAILABLE;
#if defined(WEB_WATCH_EVENTS) && !defined(WEB_WATCH_FIXTURE)
#ifdef WEB_WATCH_ROUNDS
    if (atexit(metrics)) return UNAVAILABLE;
#endif
    struct events ev;
    if (!events_open(&ev, &e)) {
        events_off(&ev);
        COUNT(losses);
    }
    bool arm = true;
#endif
    for (;;) {
#ifndef WEB_WATCH_FIXTURE
#ifdef WEB_WATCH_EVENTS
        unsigned flags = DEADLINE;
        if (ev.w.ep >= 0) {
            flags = events_wait(&ev, arm);
            if (flags & LOST) {
                events_off(&ev);
                COUNT(losses);
                flags = DEADLINE;
            } else if (flags & DEADLINE) COUNT(timers);
        } else {
            struct timespec delay = {2, 0};
            if (clock_nanosleep(CLOCK_MONOTONIC, 0, &delay, NULL)) return RETRY;
            COUNT(timers);
        }
        if (getppid() != parent) return RETRY;
#else
        struct timespec delay = {2, 0};
        if (clock_nanosleep(CLOCK_MONOTONIC, 0, &delay, NULL) || getppid() != parent)
            return RETRY;
#endif
#endif
        status = child_status(&e, parent, &start);
        if (status) return status;
        struct stat st;
        if (!stat(RUN "/stop", &st)) return 0;
        if (errno != ENOENT) return RETRY;
#if defined(WEB_WATCH_EVENTS) && !defined(WEB_WATCH_FIXTURE)
        arm = (flags & DEADLINE) != 0;
        if (!arm) {
            /* Only additional checks, between the mandatory full samples.
             * A file event always rereads and hashes the local identity. */
            if ((flags & CHECK_IDENTITY) && !identity(&e)) return RETRY;
            if ((flags & CHECK_LAN) && (!lan(&e) || !listener(&e))) return RETRY;
            continue;
        }
#endif
        if (!lan(&e) || !identity(&e) || !listener(&e)) return RETRY;
#ifdef WEB_WATCH_ROUNDS
        static unsigned rounds;
        if (++rounds >= WEB_WATCH_ROUNDS) return 0;
#endif
    }
}
