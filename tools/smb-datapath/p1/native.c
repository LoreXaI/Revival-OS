/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Standalone preflight. Only anonymous synthetic memory. No file or socket. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

enum { PAGE = 4096, CAP = 122976, PAGES = (CAP+PAGE-1)/PAGE };

int main(void)
{
    if (sysconf(_SC_PAGESIZE) != PAGE)
        return 2;
    unsigned char *p = mmap(NULL, CAP, PROT_READ|PROT_WRITE,
                            MAP_PRIVATE|MAP_ANONYMOUS, -1, 0);
    if (!p || p == MAP_FAILED)
        return 3;
    if (madvise(p, CAP, MADV_DONTFORK) || madvise(p, CAP, MADV_DONTDUMP))
        return 4;
    memset(p, 0x55, CAP);
    explicit_bzero(p, CAP);
    unsigned char resident[PAGES];
    if (mincore(p, CAP, resident))
        return 5;
    pid_t child = fork();
    if (child < 0)
        return 6;
    if (!child) {
        for (size_t j = 0; j < PAGES; j++)
            if (mincore(p+j*PAGE, PAGE, resident) != -1 || errno != ENOMEM)
                _exit(7);
        _exit(0);
    }
    int status;
    if (waitpid(child, &status, 0) != child || !WIFEXITED(status))
        return 8;
    for (size_t j = 0; j < CAP; j++)
        if (p[j] != 0)
            return 9;
    if (munmap(p, CAP))
        return 10;
    if (WEXITSTATUS(status))
        return WEXITSTATUS(status);
    puts("P1 page=4096 pages=31 child_absent=31 parent_zero=122976");
    return 0;
}
