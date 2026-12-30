// SPDX-License-Identifier: GPL-3.0-or-later
/* Test-only runner. A synthetic rename at the liveness check must cause fallback. */
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <string.h>
#ifndef SN_ROOT
#error Synthetic root required
#endif
_Static_assert(sizeof(SN_ROOT) > 1, "Synthetic root required");

int healthy_smb(void);
int healthy_nfs(void);
int __real_kill(pid_t, int);
int __wrap_kill(pid_t, int);
static const char *move;
static int moved;

int __wrap_kill(pid_t pid, int sig)
{
    if (sig != 0) abort();
    if (move && !moved) {
        char target[512];
        if (snprintf(target, sizeof(target), "%s/%s", SN_ROOT, move) >= (int)sizeof(target) ||
            rename(SN_ROOT "/replaced", target) != 0) abort();
        moved = 1;
    }
    return __real_kill(pid, sig);
}

int main(int argc, char **argv)
{
    if (argc < 2 || argc > 3) return 2;
    int (*check)(void) = !strcmp(argv[1], "smb") ? healthy_smb : healthy_nfs;
    move = argv[2];
    int first = open(SN_ROOT, O_RDONLY);
    if (first < 0 || close(first)) return 3;
    int result = check();
    if (move && !moved) return 4;
    if (!move && check() != result) return 5;
    int last = open(SN_ROOT, O_RDONLY);
    if (last != first || close(last)) return 6;
    printf("%d\n", result);
    return 0;
}
