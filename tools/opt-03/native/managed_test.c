// SPDX-License-Identifier: GPL-3.0-or-later
/* Only for managed_test.py on a synthetic root. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <unistd.h>

#ifndef SN_ROOT
#error "managed_test requires a private root"
#endif
_Static_assert(sizeof(SN_ROOT) > 2, "empty test root");
#define RT SN_ROOT "/run/revival-rtorrent"
int healthy_rtorrent(void);
int healthy_observer(void);
int sn_storage_same(void);
int __real_flock(int fd, int op);
int __wrap_flock(int fd, int op);
static int guard_calls, locks;
static const char *fault;

int __wrap_flock(int fd, int op)
{
    locks++;
    if (locks == 2 && !strcmp(fault, "worker-error")) {
        errno = ENOLCK;
        return -1;
    }
    return __real_flock(fd, op);
}

int sn_storage_same(void)
{
    guard_calls++;
    int fd = open(RT "/manage.lock", O_WRONLY);
    if (fd < 0 || !__real_flock(fd, LOCK_EX | LOCK_NB) || errno != EWOULDBLOCK || close(fd))
        abort();  /* The caller must own the management lock throughout. */
    if (!strcmp(fault, "guard-error"))
        return -1;
    if (!strcmp(fault, "guard-change"))
        return 0;
    if (!strcmp(fault, "swap-lock") && rename(RT "/spare", RT "/manage.lock"))
        abort();
    if (!strcmp(fault, "swap-intent") && rename(RT "/spare", RT "/recovery-intent"))
        abort();
    return 1;
}

int main(int argc, char **argv)
{
    if (argc != 3 || (strcmp(argv[1], "observer") && strcmp(argv[1], "rt")))
        return 2;
    fault = argv[2];
    int is_rt = !strcmp(argv[1], "rt");
    int result = is_rt ? healthy_rtorrent() : healthy_observer();
    if (result != 0 && result != 1)
        return 3;
    if (result && (guard_calls != is_rt || locks != 2 - is_rt))
        return 4;
    printf("%d\n", result);
    return 0;
}
