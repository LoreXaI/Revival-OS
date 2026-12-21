/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Test-only. Single-threaded evaluator, no child processes, no output during acquisition. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/file.h>
#include <time.h>

struct point {
    int op, rc, error, invalid;
    int64_t empty_before, elapsed, empty_after;
};
enum { LIMIT = 16 };
static struct point row[LIMIT];
static unsigned n;
static int overflow;

extern int __real_flock(int, int);

static int64_t ns(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) return -1;
    return (int64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

int __wrap_flock(int fd, int op) {
    int saved = errno;
    int64_t p = ns();
    int64_t q = ns();
    int64_t a = ns();
    errno = saved;
    int rc = __real_flock(fd, op);
    int err = errno;
    int64_t b = ns();
    int64_t x = ns();
    int64_t y = ns();
    if (n == LIMIT) overflow = 1;
    else row[n++] = (struct point){
        op, rc, rc ? err : 0, p < 0 || q < p || a < q || b < a || x < b || y < x,
        q - p, b - a, y - x
    };
    errno = err;
    return rc;
}

__attribute__((destructor))
static void report(void) {
    for (unsigned i = 0; i < n; ++i) {
        const struct point *r = row + i;
        fprintf(stderr, "FW %u %d %d %d %d %lld %lld %lld\n", i, r->op, r->rc, r->error,
                r->invalid, (long long)r->empty_before, (long long)r->elapsed,
                (long long)r->empty_after);
    }
    fprintf(stderr, "END %u %d\n", n, overflow);
}
