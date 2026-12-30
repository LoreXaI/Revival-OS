// SPDX-License-Identifier: GPL-3.0-or-later
/* A single bounded foreground run. No shell, no paths provided by the caller.
 * Re-exec the exact same image with an empty environment and no useful work.
 * The return of vfork/spawn can already include the child's exit or exec. */
#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <spawn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum method { FORK, VFORK, FORK_EXEC, VFORK_EXEC, SPAWN, COUNT };
static const char *const names[COUNT] = {"fork", "vfork", "fork_exec", "vfork_exec", "spawn"};
enum { ROUNDS = 20 };
struct sample { uint64_t start, issued, done; struct rusage child; };
static struct sample runs[ROUNDS + 1][COUNT];
static char *const args[] = {"bench-fork", "leaf", NULL};
static char *const empty[] = {NULL};

static uint64_t ns(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) _exit(70);
    return (uint64_t)t.tv_sec*1000000000 + t.tv_nsec;
}

static pid_t launch(enum method m)
{
    pid_t pid;
    if (m == SPAWN)
        return posix_spawn(&pid, "/proc/self/exe", NULL, NULL, args, empty) ? -1 : pid;
    if (m == VFORK || m == VFORK_EXEC) pid = vfork();
    else pid = fork();
    if (pid != 0) return pid;
    if (m == FORK || m == VFORK) _exit(0);
    execve("/proc/self/exe", args, empty);
    _exit(127);
}

static long us(struct timeval t) { return t.tv_sec*1000000L + t.tv_usec; }

int main(int argc, char **argv)
{
    if (argc != 2) return 64;
    if (!strcmp(argv[1], "leaf")) _exit(0);
    if (strcmp(argv[1], "run")) return 64;
    uint64_t end = ns() + UINT64_C(7500000000);
    for (unsigned r = 0; r <= ROUNDS; ++r) {
        for (unsigned i = 0; i < COUNT; ++i) {
            unsigned k = (r % 2) ? i : COUNT-1-i;
            struct sample *s = &runs[r][k];
            int status;
            s->start = ns();
            if (s->start >= end) return 75;
            pid_t pid = launch(k), got;
            s->issued = ns();
            if (pid < 0) return 71;
            do got = wait4(pid, &status, 0, &s->child); while (got < 0 && errno == EINTR);
            s->done = ns();
            if (got != pid || !WIFEXITED(status) || WEXITSTATUS(status)) return 72;
            if (s->done >= end) return 75;
        }
    }
    /* Include warmup 0. No printing or sampling of /proc inside the loop. */
    for (unsigned r = 0; r <= ROUNDS; ++r) {
        for (unsigned i = 0; i < COUNT; ++i) {
            unsigned k = (r % 2) ? i : COUNT-1-i;
            struct sample *s = &runs[r][k];
            printf("SN_FORK %u %s %" PRIu64 " %" PRIu64 " %" PRIu64 " %ld %ld %ld %ld\n",
                   r, names[k], s->start, s->issued, s->done, us(s->child.ru_utime),
                   us(s->child.ru_stime), s->child.ru_nvcsw, s->child.ru_nivcsw);
        }
    }
    return fflush(stdout) || ferror(stdout);
}
