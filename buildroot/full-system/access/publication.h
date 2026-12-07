#ifndef REVIVAL_ACCOUNT_PUBLICATION_H
#define REVIVAL_ACCOUNT_PUBLICATION_H

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#define ACCOUNT_RUN "/run/revival-accounts"
#define ACCOUNT_LOCK "publish.lock"
#define ACCOUNT_RECEIPT "published"

static inline bool initial_mount_namespace(void)
{
    struct stat self, init;
    return stat("/proc/self/ns/mnt", &self) == 0 && stat("/proc/1/ns/mnt", &init) == 0 &&
        self.st_dev == init.st_dev && self.st_ino == init.st_ino;
}

static inline bool publication_file(int fd, struct stat *st)
{
    return fstat(fd, st) == 0 && S_ISREG(st->st_mode) && (st->st_mode & 07777) == 0600 &&
        st->st_uid == 0 && st->st_gid == 0 && st->st_nlink == 1;
}

static inline int publication_dir(bool create)
{
    if (!initial_mount_namespace())
        return -1;
    if (create && mkdir(ACCOUNT_RUN, 0700) != 0 && errno != EEXIST)
        return -1;
    int fd = open(ACCOUNT_RUN, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    struct stat st;
    if (fd >= 0 && (fstat(fd, &st) != 0 || !S_ISDIR(st.st_mode) || (st.st_mode & 07777) != 0700 ||
                    st.st_uid != 0 || st.st_gid != 0)) {
        close(fd);
        return -1;
    }
    return fd;
}

static inline int publication_lock(int dir, bool exclusive)
{
    int flags = (exclusive ? O_CREAT | O_RDWR : O_RDONLY) | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC;
    int fd = openat(dir, ACCOUNT_LOCK, flags, 0600);
    struct stat st;
    if (fd >= 0 && (!publication_file(fd, &st) || flock(fd, (exclusive ? LOCK_EX : LOCK_SH) | LOCK_NB) != 0)) {
        close(fd);
        return -1;
    }
    return fd;
}

static inline int projection_delegate(int dir, const char *request)
{
    if (!request || !*request || strspn(request, "0123456789") != strlen(request))
        return -1;
    errno = 0;
    long id = strtol(request, NULL, 10);
    if (errno || id < 3 || id > INT_MAX)
        return -1;
    int reference = openat(dir, ACCOUNT_LOCK, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (reference < 0)
        return -1;
    struct stat expected, actual;
    bool same = publication_file(reference, &expected) && publication_file((int)id, &actual) &&
        expected.st_dev == actual.st_dev && expected.st_ino == actual.st_ino;
    close(reference);
    /* Delegation shares the original open file description, not only the inode. */
    return same && flock((int)id, LOCK_EX | LOCK_NB) == 0 ? (int)id : -1;
}

static inline int account_state_delegate(int directory, const char *descriptor)
{
    if (!descriptor || !*descriptor || strspn(descriptor, "0123456789") != strlen(descriptor))
        return -1;
    errno = 0;
    long id = strtol(descriptor, NULL, 10);
    struct stat expected, actual;
    if (errno || id < 3 || id > INT_MAX || fstat(directory, &expected) != 0 ||
        fstat((int)id, &actual) != 0 || expected.st_dev != actual.st_dev || expected.st_ino != actual.st_ino)
        return -1;
    if (flock(directory, LOCK_EX | LOCK_NB) == 0) {
        flock(directory, LOCK_UN);
        return -1;
    }
    return errno == EWOULDBLOCK && flock((int)id, LOCK_EX | LOCK_NB) == 0 ? (int)id : -1;
}

static inline bool invalidate_publication(int dir)
{
    return unlinkat(dir, ACCOUNT_RECEIPT, 0) == 0 || errno == ENOENT;
}

#endif
