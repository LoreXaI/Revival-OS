/* Fixtures only, never linked to the bench executable. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

ssize_t __real_readlinkat(int, const char *, char *, size_t);
ssize_t __wrap_readlinkat(int fd, const char *path, char *out, size_t size)
{
    static int hits;
    ssize_t n = __real_readlinkat(fd, path, out, size);
    if (strcmp(path, "2") || ++hits != 1)
        return n;
    /* Only the private fixture created as the working directory. */
    const char *mode = getenv("FAULT");
    if (!mode || access("fixture/.synthetic", F_OK))
        _exit(70);
    if (!strcmp(mode, "lost")) {
        if (unlink("fixture/42/fd/2"))
            _exit(71);
    } else if (!strcmp(mode, "inode")) {
        if (rename("fixture/new-link", "fixture/42/fd/2"))
            _exit(72);
    } else if (!strcmp(mode, "start")) {
        if (rename("fixture/restart", "fixture/42/stat"))
            _exit(73);
    } else if (!strcmp(mode, "replaced")) {
        if (rename("fixture/42", "fixture/retired") ||
            rename("fixture/other", "fixture/42"))
            _exit(74);
    } else if (!strcmp(mode, "image")) {
        if (rename("fixture/new-image", "fixture/42/exe"))
            _exit(75);
    } else if (!strcmp(mode, "added")) {
        if (rename("fixture/new-link", "fixture/42/fd/8"))
            _exit(76);
    } else if (strcmp(mode,"ok"))
        _exit(77);
    return n;
}
