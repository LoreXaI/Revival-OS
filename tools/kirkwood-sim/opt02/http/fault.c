/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Test-only link wrapper for the two paired binaries, no client input. */
#define _GNU_SOURCE
#include <sys/sendfile.h>
#include <errno.h>
#include <stdlib.h>
#include <unistd.h>
extern ssize_t __real_sendfile64(int,int,off64_t*,size_t);
ssize_t __wrap_sendfile64(int o,int i,off64_t *pos,size_t size) {
    static unsigned calls;
    const char *f = getenv("PROBE_HTTP");
    if (f && ++calls == 1) {
        (void)!write(2,"HTTPFAULT\n",10);
        if (*f=='f'){errno=EINVAL;return -1;}
        if (*f=='e'){errno=EAGAIN;return -1;}
        if (*f=='i'){errno=EINTR;return -1;}
        if (*f=='s' && size>8191) size=8191;
    }
    return __real_sendfile64(o,i,pos,size);
}
