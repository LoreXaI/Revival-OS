// SPDX-License-Identifier: GPL-3.0-or-later
/* Fast path for a proven no-op. All actions, including publication, stay
 * with the original check, under the same open check.lock description. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <dirent.h>
#include <fnmatch.h>
#include <stdbool.h>
#include <stdlib.h>
#include <signal.h>
#include <time.h>
#include <sys/file.h>
#include <sys/wait.h>

#ifndef SN_ROOT
#define SN_ROOT ""
#elif !defined(SN_FIXTURE)
#error "prefix requires isolated test headers"
#endif
#include "sn-admission.h"
#include "sn-check.h"

#define SUP SN_ROOT "/run/revival-supervision"
#define MD SN_ROOT "/sys/class/block/md0/md"
#define RUN SN_ROOT "/run/"
#define STATE SN_ROOT "/var/lib/revival-state"
#define TESTING (sizeof(SN_ROOT) != 1)
#define INPUT (O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK | O_RDONLY)

int healthy_discovery(void);
int healthy_smb(void);
int healthy_nfs(void);
int healthy_rtorrent(void);
int healthy_observer(void);

static struct revival_ticket gate;

#ifdef SN_MEASURE
/* Only the measurement build accepts the keeper's private nonblocking pipe.
 * A missing witness excludes a measurement, never a service check. */
static bool trace_cycle;

static void prepare_trace(void)
{
    struct stat s;
    int flags = fcntl(7, F_GETFL);
    if (flags == -1) return;
    if ((flags & (O_ACCMODE | O_NONBLOCK)) == (O_WRONLY | O_NONBLOCK) &&
        !fstat(7, &s) && S_ISFIFO(s.st_mode) && !fcntl(7, F_SETFD, FD_CLOEXEC))
        trace_cycle = true;
    else
        close(7);
}

static unsigned long long monotonic_ns(void)
{
    struct timespec t;
    if (!trace_cycle || clock_gettime(CLOCK_MONOTONIC, &t)) return 0;
    return (unsigned long long)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void marker(unsigned long long begin, const char *why, unsigned mask,
                   int fallback, int rc)
{
    unsigned long long end = monotonic_ns();
    if (!begin || end < begin) return;
    char row[192];
    int n = snprintf(row, sizeof(row),
        "SN_CYCLE start_ns=%llu stop_ns=%llu reason=%s mask=%u fallback=%d rc=%d\n",
        begin, end, why, mask, fallback, rc);
    if (n <= 0 || (size_t)n >= sizeof(row)) return;
    struct sigaction old, ignore = {.sa_handler = SIG_IGN};
    sigemptyset(&ignore.sa_mask);
    if (sigaction(SIGPIPE, &ignore, &old)) return;
    ssize_t delivered = write(7, row, (size_t)n);
    if (delivered != n) trace_cycle = false;
    sigaction(SIGPIPE, &old, NULL);
}
#endif

int sn_storage_same(void)
{
    return revival_revalidate(&gate);
}

static bool absent(const char *path)
{
    struct stat s;
    return lstat(path, &s) < 0 && errno == ENOENT;
}

static bool owned(const struct stat *s)
{
    return s->st_uid == (TESTING ? geteuid() : 0) &&
           s->st_gid == (TESTING ? getegid() : 0);
}

static bool safe_run(void)
{
    struct stat s;
    return !lstat(SUP, &s) && S_ISDIR(s.st_mode) && owned(&s) &&
           (s.st_mode & 07777) == 0755;
}

static bool normal(void)
{
    return safe_run() && absent(SUP "/shutdown") && absent(SUP "/maintenance") &&
           absent(STATE "/storage-layout-hold") && absent(RUN "revival-network-edit/pending");
}

static bool same_as(int fd, const char *path, mode_t mode)
{
    struct stat s;
    return fstat(fd, &s) == 0 && S_ISREG(s.st_mode) && owned(&s) &&
           (s.st_mode & 07777) == mode && s.st_nlink == 1 && revival_still_current(path, &s);
}

static bool equals(const char *path, const char *want, mode_t mode)
{
    int fd = open(path, INPUT);
    if (fd < 0) return false;
    char data[128], last;
    size_t n = strlen(want);
    bool ok = n < sizeof(data) && read(fd, data, sizeof(data)) == (ssize_t)n &&
              !memcmp(want, data, n) && read(fd, &last, 1) == 0 &&
              (!mode || same_as(fd, path, mode));
    return !close(fd) && ok;
}

static bool healthy_md(void)
{
    return equals(MD "/level", "raid1\n", 0) &&
           equals(MD "/degraded", "0\n", 0) &&
           equals(MD "/sync_action", "idle\n", 0);
}

/* Treat even a malformed/unknown boot transaction as work for the shell. */
static bool no_boot_work(void)
{
    DIR *dir = opendir(SN_ROOT "/run");
    if (!dir) return false;
    bool ok = false;
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(dir);
        if (!entry) {
            ok = !errno;
            break;
        }
        const char *name = entry->d_name;
        if (strncmp(name, "revival-boot-", 13)) continue;
        if (!fnmatch("revival-boot-*.owner", name, 0)) break;
        char path[PATH_MAX];
        int n = snprintf(path, sizeof(path), RUN "%s", name);
        if (n <= 0 || (size_t)n >= sizeof(path)) break;
        if (!fnmatch("revival-boot-*.clients", name, 0)) {
            if ((size_t)n + sizeof("/services") > sizeof(path)) break;
            strcpy(path+n, "/services");
            if (!absent(path)) break;
        } else if (!fnmatch("revival-boot-*.status", name, 0) &&
                   !equals(path, "complete\n", 0600)) break;
    }
    return !closedir(dir) && ok;
}

static bool ordinary_gate(void)
{
    return absent(REVIVAL_GATE_DIR "resume-rtorrent") &&
           absent(REVIVAL_GATE_DIR "resume-amule") &&
           absent(REVIVAL_GATE_DIR "power-attempt");
}

static const char *const intents[] = {
    RUN "revival-smb/recovery-intent", RUN "revival-nfs-read-only/recovery-intent",
    RUN "revival-rtorrent/recovery-intent", RUN "revival-observer-service/recovery-intent"
};
static const char *const modes[] = {"read-only\n", "read-write\n", "managed\n"};

static int read_mode(unsigned i)
{
    for (unsigned j = i >= 2 ? 2 : 0; j < (i >= 2 ? 3u : 2u); ++j)
        if (equals(intents[i], modes[j], 0600)) return (int)j;
    return -1;
}

static const char *classify(unsigned *mask)
{
    *mask = 0;
    memset(&gate, 0, sizeof(gate));
    if (!normal()) return "control";
    if (!healthy_md()) return "array";
    if (!equals(SUP "/snapshot", "mode=normal\nraid=healthy\n", 0644)) return "snapshot";
    if (!revival_permit(&gate) || !ordinary_gate()) return "storage";
    if (!no_boot_work()) return "boot";
    int wanted[4];
    for (unsigned i = 0; i < 4; ++i) {
        wanted[i] = read_mode(i);
        if (wanted[i] < 0) return "intent";
    }
    if (healthy_smb()) *mask |= 1;
    if (healthy_nfs()) *mask |= 2;
    if (!sn_storage_same()) return "changed";
    if (healthy_rtorrent()) *mask |= 4;
    if (healthy_observer()) *mask |= 8;
    if (!access(SN_ROOT "/usr/sbin/revival-discovery", X_OK) && healthy_discovery())
        *mask |= 16;
    for (unsigned i = 0; i < 4; ++i)
        if (read_mode(i) != wanted[i]) return "intent_changed";
    if (!normal() || !healthy_md() || !no_boot_work() || !ordinary_gate() ||
        !sn_storage_same() || !equals(SUP "/snapshot", "mode=normal\nraid=healthy\n", 0644))
        return "changed";
    return *mask == 31 ? "ok" : "service";
}

static int bind_lock(const char *path, int slot, bool create)
{
    int fd = open(path, O_CLOEXEC | O_WRONLY | O_NONBLOCK | O_NOFOLLOW |
                        (create ? O_CREAT : 0), 0600);
    if (fd < 0) return -1;
    if (fd != slot) {
        if (dup3(fd, slot, O_CLOEXEC) < 0) {
            close(fd);
            return -1;
        }
        close(fd);
    }
    bool ok = same_as(slot, path, 0600);
    if (ok && flock(slot, LOCK_EX | LOCK_NB) < 0) {
        int busy = errno == EWOULDBLOCK;
        close(slot);
        return busy ? 0 : -1;
    }
    if (!ok || !same_as(slot, path, 0600)) {
        close(slot);
        return -1;
    }
    return 1;
}

static int finish(pid_t child)
{
    if (child < 0) return 1;
    int status;
    pid_t got;
    do got = waitpid(child, &status, 0); while (got < 0 && errno == EINTR);
    return got != child || !WIFEXITED(status) || WEXITSTATUS(status) != 0;
}

/* Exactly one fallback. No decisions, proof, or partial results cross exec.
 * Keep the original open file description, as flock is tied to it. */
static int slow_path(void)
{
    pid_t pid = fork();
    if (pid != 0) return finish(pid);
    if (close(8) || fcntl(9, F_SETFD, 0) < 0) _exit(70);
    execl(SN_BUSYBOX, "sh", "-c", sn_check, "/usr/sbin/revival-supervise",
          "check", (char *)NULL);
    _exit(71);
}

static int cycle(bool observe)
{
#ifdef SN_MEASURE
    unsigned long long start = monotonic_ns();
#endif
    unsigned mask = 0;
    int locked = bind_lock(SUP "/check.lock", 9, !observe);
    const char *why = locked == 1 ? classify(&mask) : locked == 0 ? "busy" : "lock";
    if (locked == 1 && (!same_as(9, SUP "/check.lock", 0600) ||
        (!observe && !same_as(8, SUP "/worker.lock", 0600)))) {
        close(9);
        return 1;
    }
    bool fast = !strcmp(why, "ok");
    memset(&gate, 0, sizeof(gate));
    int rc = 0;
    if (observe) {
        printf("SN_OBSERVE reason=%s mask=%u\n", why, mask);
        rc = fast ? 0 : 3;
    } else if (locked < 0) {
        rc = 1;
    } else if (locked && !fast) {
        rc = slow_path();
    }
    if (locked == 1 && close(9)) return 1;
#ifdef SN_MEASURE
    if (!observe) marker(start, why, mask, locked == 1 && !fast, rc);
#endif
    return rc;
}

static int delay(void)
{
    /* The independent laboratory custodian binds a pidfd to this exact
     * BusyBox child. Keep it even in the native reference implementation. */
    pid_t pid = fork();
    if (pid != 0) return finish(pid);
    if (close(8)) _exit(70);
    execl(SN_BUSYBOX, "sleep", "15", (char *)NULL);
    _exit(71);
}

int main(int argc, char **argv)
{
    if (argc != 2 || (!TESTING && (getuid() || geteuid() || getgid() || getegid())))
        return 64;
    umask(077);
    if (chdir(SN_ROOT "/") || !safe_run()) return 65;
    if (!strcmp(argv[1], "observe")) return cycle(true);
    if (strcmp(argv[1], "run")) return 64;
#ifdef SN_MEASURE
    prepare_trace();
#endif
    int lock = bind_lock(SUP "/worker.lock", 8, true);
    if (lock != 1) return lock ? 1 : 0;
    while (absent(SUP "/shutdown")) {
        if (!same_as(8, SUP "/worker.lock", 0600) || cycle(false) || delay()) return 1;
    }
    return 0;
}
