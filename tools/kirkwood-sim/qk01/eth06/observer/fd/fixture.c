/* Host-only fixture. All paths relative to an isolated synthetic tree. */
#define _GNU_SOURCE
#include "listener_fd.h"
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static const char *fault;
static unsigned calls;
ssize_t __real_readlinkat(int, const char *, char *, size_t);
ssize_t __wrap_readlinkat(int dir, const char *name, char *buf, size_t size)
{
    ++calls;
    if (!strcmp(fault, "denied") || (!strcmp(fault, "first") && calls == 1)) {
        errno = EACCES;
        return -1;
    }
    if (calls == 2 && !strcmp(fault, "lost")) {
        errno = ENOENT;
        return -1;
    }
    if (calls == 2 && !strcmp(fault, "changed")) {
        memcpy(buf, "socket:[91]", 11);
        return 11;
    }
    ssize_t n = __real_readlinkat(dir, name, buf, size);
    if (calls == 1 && !strcmp(fault, "start"))
        assert(!rename("fixture/42/newstat", "fixture/42/stat"));
    if (calls == 1 && !strcmp(fault, "pid")) {
        assert(!rename("fixture/42", "fixture/original"));
        assert(!rename("fixture/newpid", "fixture/42"));
    }
    return n;
}
int main(int argc, char **argv)
{
    assert(argc == 3);
    fault = argv[1];
    unsigned limit = (unsigned)strtoul(argv[2], NULL, 10);
    int root = open("fixture", O_DIRECTORY | O_RDONLY | O_NOFOLLOW);
    assert(root >= 0);
    struct listener_fd_counts n;
    assert(listener_fd_check(-1, 42, 789, 90, 8, &n));
    assert(listener_fd_check(root, 1, 789, 90, 8, &n));
    assert(listener_fd_check(root, 42, 0, 90, 8, &n));
    assert(listener_fd_check(root, 42, 789, 0, 8, &n));
    assert(listener_fd_check(root, 42, 789, 90, 8, NULL));
    int rc = listener_fd_check(root, 42, 789, 90, limit, &n);
    assert(calls == n.link_reads && calls <= n.examined + 1);
    assert(n.examined <= limit && n.stat_reads <= 2 && !close(root));
    printf("%d %u %u %u %u\n", !rc, n.stat_reads, n.examined, n.link_reads, n.confirmed);
    return 0;
}
