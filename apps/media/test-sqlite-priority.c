/* QEMU user-mode test only. Sample the calling task at the SQLite boundary. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdio.h>
#include <sys/resource.h>
#include <unistd.h>

typedef struct sqlite3 sqlite3;

int sqlite3_open(const char *path, sqlite3 **db)
{
    int saved = errno;
    int (*next)(const char *, sqlite3 **) = dlsym(RTLD_NEXT, "sqlite3_open");
    errno = 0;
    int nice_value = getpriority(PRIO_PROCESS, 0);
    if (!next || errno)
        _exit(1);
    dprintf(2, "test sqlite3_open pid=%d parent=%d nice=%d\n", getpid(), getppid(), nice_value);
    errno = saved;
    return next(path, db);
}
