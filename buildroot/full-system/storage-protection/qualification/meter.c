/* SPDX-License-Identifier: GPL-3.0-or-later
 * Guest-only meter. Only the disposable evaluator fixture runs as a child. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static long long us(struct timeval t)
{
    return (long long)t.tv_sec*1000000 + t.tv_usec;
}

static long long ns(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t))
        exit(1);
    return (long long)t.tv_sec*1000000000 + t.tv_nsec;
}

static void trial(int variant, int index)
{
    const char *path = variant ? "/tx" : "/base";
    const char *root = variant ? "/run/b" : "/run/a";
    long long start = ns();
    pid_t pid = fork();
    if (pid < 0)
        exit(1);
    if (!pid) {
        execl(path, path, "evaluate", "--fixture", root, (char *)NULL);
        _exit(127);
    }
    struct rusage r;
    int status;
    if (wait4(pid, &status, 0, &r) != pid || !WIFEXITED(status) || WEXITSTATUS(status))
        exit(1);
    long long elapsed = ns()-start;
    if (index >= 0)
        printf("TX_ROW %d %d %lld %lld %lld %ld %ld\n", index, variant,
               us(r.ru_utime), us(r.ru_stime), elapsed, r.ru_maxrss, r.ru_minflt);
}

int main(int argc, char **argv)
{
    if (argc != 2 || getppid() != 1 || access("/qk-tx", F_OK))
        return 2;
    umask(0077);
    int order = argv[1][0] == '1';
    for (int i = -32; i < 32; ++i) {
        int first = order ^ (i % 2 != 0);
        trial(first, i);
        trial(!first, i);
    }
    return 0;
}
