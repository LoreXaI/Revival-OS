// SPDX-License-Identifier: GPL-3.0-or-later
// Private synthetic hierarchy only. No command, identity or path arguments.
#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { BASE, NESTED, ERROR_CHILD, NO_RECEIPT };
typedef struct {
    unsigned created, reaped, before, after, seen_pending, early_credit, receipts;
    int64_t children_us, child_wait_us, self_us;
} Report;

static void require(int ok) {
    if (!ok) _exit(70);
}

static int64_t micros(struct timeval v) {
    return (int64_t)v.tv_sec * 1000000 + v.tv_usec;
}

static int64_t usage(int scope) {
    struct rusage u;
    require(getrusage(scope, &u) == 0);
    return micros(u.ru_utime) + micros(u.ru_stime);
}

static int64_t cpu_ns(void) {
    struct timespec t;
    require(clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t) == 0);
    return (int64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void work(void) {
    int64_t end = cpu_ns() + 2000000;
    while (cpu_ns() < end) {}
}

// Synchronous single-threaded fixture, no concurrent creation or reaping.
static unsigned children(void) {
    FILE *f = fopen("/proc/thread-self/children", "r");
    require(f != NULL);
    unsigned n = 0;
    int pid;
    while (fscanf(f, "%d", &pid) == 1) ++n;
    require(feof(f) && !ferror(f));
    require(fclose(f) == 0);
    return n;
}

static void terminal(pid_t p, int *status, struct rusage *u) {
    pid_t rc;
    do rc = wait4(p, status, 0, u); while (rc < 0 && errno == EINTR);
    require(rc == p);
}

static void send_report(int fd, const Report *r) {
    require(write(fd, r, sizeof *r) == (ssize_t)sizeof *r);
}

static void channel(int mode, int fd) {
    Report r = {0};
    int bad = 0;
    r.before = children();
    int64_t base = usage(RUSAGE_CHILDREN);
    for (unsigned i = 0; i < 2; ++i) {
        work();
        if (mode == BASE) continue;
        int64_t previous = usage(RUSAGE_CHILDREN);
        pid_t p = fork();
        require(p >= 0);
        if (!p) {
            close(fd);
            work();
            pid_t g = fork();
            require(g >= 0);
            if (!g) {
                work();
                _exit(mode == ERROR_CHILD && i == 1 ? 17 : 0);
            }
            struct rusage gu;
            int st;
            terminal(g, &st, &gu);
            _exit(WIFEXITED(st) && WEXITSTATUS(st) == 0 ? 0 : 17);
        }
        ++r.created;
        siginfo_t si = {0};
        require(waitid(P_PID, p, &si, WEXITED | WNOWAIT) == 0 && si.si_pid == p);
        r.seen_pending += children();
        if (usage(RUSAGE_CHILDREN) != previous) ++r.early_credit;
        struct rusage u;
        int st;
        terminal(p, &st, &u);
        ++r.reaped;
        r.child_wait_us += micros(u.ru_utime) + micros(u.ru_stime);
        if (!WIFEXITED(st) || WEXITSTATUS(st) != 0) bad = 1;
        if (!(mode == NO_RECEIPT && i == 1)) ++r.receipts;
    }
    r.after = children();
    r.children_us = usage(RUSAGE_CHILDREN) - base;
    r.self_us = usage(RUSAGE_SELF);
    send_report(fd, &r);
    close(fd);
    _exit(bad ? 17 : 0);
}

int main(int argc, char **argv) {
    const char *names[] = {"base", "nested", "child-error", "gap"};
    if (argc != 2) return 64;
    int mode;
    for (mode=0; mode < 4 && strcmp(argv[1], names[mode]); ++mode) {}
    if (mode == 4) return 64;
    int fds[2];
    require(children() == 0 && pipe(fds) == 0);
    pid_t p = fork();
    require(p >= 0);
    if (!p) {
        close(fds[0]);
        channel(mode, fds[1]);
    }
    close(fds[1]);
    Report r = {0};
    ssize_t n = read(fds[0], &r, sizeof r);
    close(fds[0]);
    struct rusage u;
    int st;
    terminal(p, &st, &u);
    require(children() == 0);
    int rc = WIFEXITED(st) ? WEXITSTATUS(st) : -1;
    unsigned expected = mode == BASE ? 0 : 2;
    int covered = n == sizeof r && !r.before && !r.after &&
        r.created == expected && r.reaped == expected && r.receipts == expected &&
        r.seen_pending == expected && !r.early_credit;
    int64_t user = micros(u.ru_utime), system = micros(u.ru_stime);
    printf("{\"case\":\"%s\",\"status\":%d,\"covered\":%s,"
           "\"direct_spawn\":%u,\"direct_wait\":%u,\"receipts\":%u,"
           "\"pending\":[%u,%u,%u],\"early_credit\":%u,"
           "\"channel_self_us\":%" PRId64 ",\"reaped_children_us\":%" PRId64 ","
           "\"sum_direct_wait_us\":%" PRId64 ",\"user_us\":%" PRId64 ","
           "\"system_us\":%" PRId64 ",\"accepted_tree_us\":",
           names[mode],rc,covered ? "true":"false",
           r.created,r.reaped,r.receipts,r.before,r.seen_pending,r.after,r.early_credit,
           r.self_us,r.children_us,r.child_wait_us,user,system);
    if (covered && !rc) printf("%" PRId64,user+system); else printf("null");
    puts("}");
    return !covered || rc ? 1 : 0;
}
