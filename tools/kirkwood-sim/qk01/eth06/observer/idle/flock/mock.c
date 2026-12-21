/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <assert.h>
#include <errno.h>
#include <sys/file.h>
extern int __wrap_flock(int, int);
static int calls;
int __real_flock(int fd, int op) {
    assert(errno == EDOM && fd == 17 + calls);
    assert(op == (calls ? LOCK_EX|LOCK_NB : LOCK_UN));
    if (calls++ == 0) return 0;
    errno = EWOULDBLOCK;
    return -1;
}
int main(void) {
    errno = EDOM;
    assert(!__wrap_flock(17, LOCK_UN) && errno == EDOM);
    assert(__wrap_flock(18, LOCK_EX|LOCK_NB) == -1 && errno == EWOULDBLOCK);
    assert(calls == 2);
    return 0;
}
