/* Host-only launcher probe. Fault injection cannot reach the installed launchers. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdlib.h>
#include <sys/resource.h>

static int read_priority(int which, id_t who)
{
    if (!getenv("TEST_NO_GETPRIORITY"))
        return getpriority(which, who);
    errno = ENOSYS;
    return -1;
}

static int write_priority(int which, id_t who, int value)
{
    if (!getenv("TEST_DENY_SETPRIORITY"))
        return setpriority(which, who, value);
    errno = EPERM;
    return -1;
}

#define getpriority read_priority
#define setpriority write_priority
#include "app-work.h"
#undef getpriority
#undef setpriority

int main(int argc, char **argv)
{
    if (argc < 2)
        return 1;
    enum app_background scope = app_apply_work(argv[1], getuid());
    if (argc == 2) {
        printf("%d %d", scope, getpriority(PRIO_PROCESS, 0));
        return 0;
    }
    execv(argv[2], &argv[2]);
    return 127;
}
