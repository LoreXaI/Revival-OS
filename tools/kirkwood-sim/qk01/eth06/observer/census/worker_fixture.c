/* Host fixture only, always under a fresh synthetic test directory. */
#define _GNU_SOURCE
#include "worker.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static const char *fault;
static unsigned links, images;
static char order[128];
static size_t used;

ssize_t __real_readlinkat(int, const char *, char *, size_t);
ssize_t __wrap_readlinkat(int dir, const char *name, char *out, size_t cap)
{
    if (!strcmp(name, "exe")) {
        ++images;
        return __real_readlinkat(dir, name, out, cap);
    }
    ++links;
    if (used+12 < sizeof order) {
        int n = snprintf(order+used, sizeof order-used, "%s%s", used?",":"", name);
        if (n <= 0 || (size_t)n >= sizeof order-used)
            exit(3);
        used += (size_t)n;
    }
    if ((!strcmp(fault,"deny-last") && links==5) ||
        (!strcmp(fault,"lost-confirm") && links==2)) {
        errno = EACCES;
        return -1;
    }
    ssize_t n=__real_readlinkat(dir,name,out,cap);
    if (!strcmp(fault,"changed") && links==2 && n>=10)
        out[8]='8';
    if (!strcmp(fault,"truncated") && links==1)
        return (ssize_t)cap;
    /* All changes below affect only files in the artificial fixture. */
    if (links==1) {
        if (!strcmp(fault,"add") && symlink("pipe:[1]", "tree/42/fd/7"))
            exit(3);
        if (!strcmp(fault,"remove") && unlink("tree/42/fd/0"))
            exit(3);
        if (!strcmp(fault,"renumber") && rename("tree/42/fd/0","tree/42/fd/6"))
            exit(3);
        if (!strcmp(fault,"start") && rename("newstat","tree/42/stat"))
            exit(3);
        if (!strcmp(fault,"pid") && (rename("tree/42","oldpid") || rename("newpid","tree/42")))
            exit(3);
        if (!strcmp(fault,"image") && rename("newimage","image"))
            exit(3);
        if (!strcmp(fault,"path") && rename("newlink","tree/42/exe"))
            exit(3);
    }
    return n;
}
int main(int argc, char **argv)
{
    if (argc!=3)
        return 3;
    fault=argv[1];
    int fd=open("tree",O_DIRECTORY|O_RDONLY|O_NOFOLLOW);
    if (fd<0)
        return 3;
    if (!strcmp(fault,"stdout") && close(1))
        return 3;
    int rc=census_fds(fd,42,789,argv[2]);
    if (close(fd))
        return 3;
    fprintf(stderr,"%u %u %s\n",images,links,order);
    return rc==0?0:rc==-1?1:3;
}
