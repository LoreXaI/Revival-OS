/* Private read-only observer for the isolated 1445 launcher. No packet data.
 * Build flags and interpretation in README.md. One JSON object per snapshot. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <dirent.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

typedef unsigned long long U;
#define REQUIRE(x) do { if (!(x)) { fprintf(stderr, "sample failed at %d\n", __LINE__); exit(2); } } while (0)
#define NS 1000000000ULL
#define ALIAS "revival-lab-smb"
static U stamp(clockid_t clock) {
    struct timespec time;
    REQUIRE(!clock_gettime(clock, &time));
    return (U)time.tv_sec * NS + time.tv_nsec;
}
static U positive(const char *s, U limit) {
    REQUIRE(*s && strspn(s, "0123456789") == strlen(s));
    errno = 0;
    U x = strtoull(s, NULL, 10);
    REQUIRE(!errno && x && x <= limit);
    return x;
}
struct task {
    int pid, ppid, pgid, sid, nthreads, alias;
    char state;
    U start, ut, st, cut, cst, minflt, majflt;
};
static int read_task(int pid, struct task *t) {
    char p[64], line[1024];
    snprintf(p, sizeof(p), "/proc/%d/stat", pid);
    FILE *f = fopen(p, "r");
    if (!f) return 0;
    char *ok = fgets(line, sizeof(line), f);
    fclose(f);
    if (!ok) return 0;
    char *name = strchr(line, '('), *end = strrchr(line, ')');
    if (!name || !end || name >= end) return 0;
    *end = 0;
    t->pid = pid;
    t->alias = !strcmp(name + 1, ALIAS);
    return sscanf(end+1, " %c %d %d %d %*s %*s %*s %llu %*s %llu %*s"
                         " %llu %llu %llu %llu %*s %*s %d %*s %llu",
        &t->state, &t->ppid, &t->pgid, &t->sid, &t->minflt, &t->majflt,
        &t->ut, &t->st, &t->cut, &t->cst, &t->nthreads, &t->start) == 12;
}
static int executable(int pid, const struct stat *exe) {
    struct stat s;
    char p[64];
    snprintf(p, sizeof(p), "/proc/%d/exe", pid);
    return !stat(p, &s) && s.st_dev == exe->st_dev && s.st_ino == exe->st_ino;
}
static void master_check(int pid, U start, U ino, const struct stat *exe) {
    struct task t;
    REQUIRE(read_task(pid, &t) && t.alias && t.start == start && t.pgid == pid &&
            t.sid == pid && executable(pid, exe));
    char dir[64], value[64], expected[64];
    snprintf(dir, sizeof(dir), "/proc/%d/fd", pid);
    snprintf(expected, sizeof(expected), "socket:[%llu]", ino);
    DIR *d = opendir(dir);
    REQUIRE(d);
    struct dirent *e;
    int seen = 0;
    while ((e = readdir(d))) {
        ssize_t n = readlinkat(dirfd(d), e->d_name, value, sizeof(value)-1);
        if (n <= 0) continue;
        value[n] = 0;
        if (!strcmp(value, expected)) { seen = 1; break; }
    }
    closedir(d);
    REQUIRE(seen);
}
static void memory(int pid) {
    static const char *names[] = {"VmRSS", "VmHWM", "RssAnon", "VmSize", "VmData",
                                  "voluntary_ctxt_switches", "nonvoluntary_ctxt_switches"};
    char buf[64], line[512], key[64];
    snprintf(buf, sizeof(buf), "/proc/%d/status", pid);
    FILE *f = fopen(buf, "r");
    if (!f) return;
    while (fgets(line, sizeof(line), f)) {
        U x;
        if (sscanf(line, "%63[^:]: %llu", key, &x) != 2) continue;
        for (size_t j = 0; j < sizeof(names)/sizeof(*names); ++j)
            if (!strcmp(key, names[j])) printf(",\"%s\":%llu", key, x);
    }
    fclose(f);
}
static void groups(int master) {
    DIR *d = opendir("/proc");
    REQUIRE(d);
    int emitted = 0, found = 0, missed = 0;
    printf(",\"groups\":[");
    for (;;) {
        errno = 0;
        struct dirent *e = readdir(d);
        if (!e) { REQUIRE(!errno); break; }
        if (*e->d_name < '1' || *e->d_name > '9') continue;
        int pid = atoi(e->d_name);
        /* Launcher creates a new session and process group before exec. */
        if (getpgid(pid) != master) continue;
        struct task t;
        if (!read_task(pid, &t) || t.pgid != master || t.sid != master) { ++missed; continue; }
        if (pid == master) found = 1;
        printf("%s{\"pid\":%d,\"ppid\":%d,\"start\":%llu,\"state\":\"%c\","
               "\"alias\":%d,\"threads\":%d,\"ut\":%llu,\"st\":%llu,"
               "\"cut\":%llu,\"cst\":%llu,\"minflt\":%llu,\"majflt\":%llu",
               emitted++ ? "," : "", pid, t.ppid, t.start, t.state, t.alias, t.nthreads,
               t.ut, t.st, t.cut, t.cst, t.minflt, t.majflt);
        memory(pid);
        struct task end;
        int stable = read_task(pid, &end) && end.start == t.start && end.pgid == master && end.sid == master;
        printf(",\"stable\":%d}", stable);
    }
    closedir(d);
    REQUIRE(found);
    printf("],\"missed\":%d", missed);
}
static void cesa(void) {
    FILE *f = fopen("/proc/interrupts", "r");
    char line[512];
    int seen = 0;
    U sum = 0;
    /* This target has one CPU. Do not silently drop extra columns. */
    if (f && fgets(line, sizeof(line), f) && strstr(line, "CPU0") && !strstr(line, "CPU1")) {
        while (fgets(line, sizeof(line), f)) {
            U irq;
            if ((strcasestr(line, "cesa") || strstr(line, "f1030000.crypto")) &&
                sscanf(line, " %*u: %llu", &irq) == 1) {
                ++seen;
                sum += irq;
            }
        }
        if (ferror(f)) seen = 0;
    }
    if (f) fclose(f);
    if (seen) printf(",\"cesa_irq\":%llu", sum);
    else printf(",\"cesa_irq\":null");
}
int main(int argc, char **argv) {
    REQUIRE(argc == 3);
    char *arg = argv[1], *pidstr = strsep(&arg, ":");
    REQUIRE(arg);
    char *startstr = strsep(&arg, ":");
    REQUIRE(arg);
    int pid = (int)positive(pidstr, INT_MAX);
    REQUIRE(pid > 1);
    U start = positive(startstr, ULLONG_MAX), ino = positive(arg, ULLONG_MAX);
    int seconds = (int)positive(argv[2], 60);
    long hz = sysconf(_SC_CLK_TCK);
    REQUIRE(hz > 0);
    struct stat exe;
    char p[64];
    snprintf(p, sizeof(p), "/proc/%d/exe", pid);
    REQUIRE(!stat(p, &exe));
    U base = stamp(CLOCK_MONOTONIC);
    for (int i = 0; i <= seconds; i++) {
        U at = base + (U)i * NS;
        struct timespec t = {.tv_sec = (time_t)(at/NS), .tv_nsec = (long)(at%NS)};
        REQUIRE(clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL) == 0);
        U begin = stamp(CLOCK_MONOTONIC);
        master_check(pid, start, ino, &exe);
        printf("{\"sample\":%d,\"master\":%d,\"hz\":%ld,\"begin_ns\":%llu,"
               "\"runqueue_ns\":null", i, pid, hz, begin);
        cesa();
        groups(pid);
        master_check(pid, start, ino, &exe);
        U cpu = stamp(CLOCK_PROCESS_CPUTIME_ID);
        printf(",\"observer_cpu_ns\":%llu,\"end_ns\":%llu}\n", cpu, stamp(CLOCK_MONOTONIC));
        REQUIRE(!fflush(stdout));
    }
    return 0;
}
