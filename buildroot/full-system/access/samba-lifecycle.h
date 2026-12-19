#ifndef REVIVAL_SAMBA_LIFECYCLE_H
#define REVIVAL_SAMBA_LIFECYCLE_H

#include "publication.h"

/* Internal wrapper exit status. No policy change or disconnect was attempted. */
#define SAMBA_RESTART_UNAVAILABLE 5

/* Preserve the open file description across wrapper calls. The wrapper closes
 * the delegated descriptor before starting a daemon. Acquire after p2 and
 * before any exclusive account-publication lock. */
static inline int samba_lifecycle_lock(const char *runtime)
{
    if (mkdir(runtime, 0700) != 0 && errno != EEXIST)
        return -1;
    int parent = open(runtime, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (parent < 0)
        return -1;
    struct stat status;
    int lock = -1;
    if (fstat(parent, &status) == 0 && status.st_mode == (S_IFDIR | 0700) &&
        status.st_uid == 0 && status.st_gid == 0)
        lock = openat(parent, "lock", O_RDWR | O_CREAT | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC, 0600);
    close(parent);
    if (lock < 0)
        return -1;
    int inherited = publication_file(lock, &status) && flock(lock, LOCK_EX | LOCK_NB) == 0 ?
        fcntl(lock, F_DUPFD, 20) : -1;
    close(lock);
    return inherited;
}

#endif
