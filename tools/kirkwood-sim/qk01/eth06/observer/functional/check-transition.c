/* SPDX-License-Identifier: GPL-3.0-or-later
 * Local ordering test. Stand-ins for the filesystem adapter and the payload.
 * Run from an empty scratch directory. No timers or concurrent writers. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define CHECK(expr) do { if (!(expr)) { fprintf(stderr, "%s\n", #expr); exit(1); } } while (0)
struct guard { int fd; };
struct response { int calls; };
static enum { NOTHING, PENDING, OVERFLOW, REPLACE, REMOVE, CARRIER } inject;

static int regular(int fd,const char *path,int flags)
{
    return openat(fd,path,O_RDONLY|flags);
}

enum state { ABSENT, PRESENT, ERROR };
static enum state presence(int fd,const char *path)
{
    struct stat s;
    if (!fstatat(fd,path,&s,AT_SYMLINK_NOFOLLOW)) return PRESENT;
    return errno==ENOENT ? ABSENT : ERROR;
}

static const char *sample_body(const struct guard *,struct response *);
#include "guard.inc"

static void create(const char *file)
{
    int fd=open(file,O_WRONLY|O_EXCL|O_CREAT,0600);
    CHECK(fd>=0 && close(fd)==0);
}

static const char *sample_body(const struct guard *g,struct response *r)
{
    CHECK(g->fd==AT_FDCWD);
    r->calls++;
    switch(inject) {
    case NOTHING: break;
    case PENDING: create(PROTECT "pending"); break;
    case OVERFLOW: create(PROTECT "overflow"); break;
    case REPLACE:
        create(PROTECT "next");
        CHECK(rename(PROTECT "next",PROTECT "gate")==0);
        break;
    case REMOVE: CHECK(unlink(PROTECT "gate")==0); break;
    case CARRIER: return "carrier";
    }
    return NULL;
}

static void expect(int action,int calls,const char *reason)
{
    struct guard g={AT_FDCWD};
    struct response r={0};
    inject=action;
    const char *got=observe(&g,&r);
    CHECK(r.calls==calls);
    if (reason) CHECK(got && !strcmp(got,reason));
    else CHECK(!got);
}

int main(void)
{
    CHECK(mkdir("run",0700)==0 && mkdir(PROTECT,0700)==0);
    create(PROTECT "gate");
    expect(NOTHING,1,NULL);
    expect(PENDING,1,"storage");
    expect(NOTHING,0,"storage");
    CHECK(unlink(PROTECT "pending")==0);
    expect(OVERFLOW,1,"storage");
    CHECK(unlink(PROTECT "overflow")==0);
    expect(REPLACE,1,"storage");
    expect(CARRIER,1,"carrier");
    expect(REMOVE,1,"storage");
    expect(NOTHING,0,"storage");
    create(PROTECT "real");
    CHECK(symlink("real",PROTECT "gate")==0);
    expect(NOTHING,0,"storage");
    CHECK(unlink(PROTECT "gate")==0);
    CHECK(rename(PROTECT "real",PROTECT "gate")==0);
    expect(NOTHING,1,NULL);
    CHECK(unlink(PROTECT "gate")==0 && rmdir(PROTECT)==0 && rmdir("run")==0);
    puts("10 transition checks passed");
    return 0;
}
