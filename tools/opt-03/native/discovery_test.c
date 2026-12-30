/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Synthetic root only. Replace one record atomically during SMB proof. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#ifndef SN_ROOT
#error Synthetic root required
#endif
_Static_assert(sizeof(SN_ROOT) > 1, "Synthetic root required");

int healthy_discovery(void);
ssize_t __real_readlinkat(int, const char *, char *, size_t);
ssize_t __wrap_readlinkat(int, const char *, char *, size_t);
static const char *change;
static int moved;

ssize_t __wrap_readlinkat(int fd, const char *name, char *out, size_t cap)
{
    if (change && !moved) {
        char path[512];
        if (snprintf(path, sizeof(path), "%s/%s", SN_ROOT, change) >= (int)sizeof(path) ||
            rename(SN_ROOT "/replacement", path)) abort();
        moved = 1;
    }
    return __real_readlinkat(fd, name, out, cap);
}

int main(int argc, char **argv)
{
    if (argc > 2) return 2;
    change = argv[1];
    int first = open(SN_ROOT, O_RDONLY);
    if (first < 0 || close(first)) return 3;
    int verdict = healthy_discovery();
    if (change && !moved) return 4;
    if (!change && healthy_discovery() != verdict) return 5;
    int last = open(SN_ROOT, O_RDONLY);
    if (last != first || close(last)) return 6;
    printf("%d\n", verdict);
    return 0;
}
