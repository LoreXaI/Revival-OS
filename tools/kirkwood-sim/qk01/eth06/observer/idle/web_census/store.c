/* SPDX-License-Identifier: GPL-3.0-or-later
 * Offline observer-cycle experiment. No writes, sockets, config selection
 * for IP binds or trial/certificate logic here. 3 delegates to the original
 * web_load_autonomous_store. Other nonzero statuses fail closed.
 */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#ifdef WEB_STORE_FIXTURE
#define BASE "state/observer"
#define OWNER getuid()
#define GROUP getgid()
#else
#define BASE "/var/lib/revival-state/observer"
#define OWNER 0
#define GROUP 0
#endif

static int owned(const struct stat *s, mode_t mode)
{
    return s->st_uid == OWNER && s->st_gid == GROUP &&
           s->st_mode == mode && (S_ISDIR(mode) || s->st_nlink == 1);
}

static int directory(int parent, const char *path)
{
    struct stat s;
    int fd = openat(parent, path, O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW);
    if (fd < 0)
        return -1;
    if (fstat(fd, &s) || !owned(&s, S_IFDIR | 0700)) {
        close(fd);
        return -1;
    }
    return fd;
}

static int same_file(const struct stat *a, const struct stat *b)
{
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino &&
           a->st_size == b->st_size &&
           a->st_ctim.tv_sec == b->st_ctim.tv_sec &&
           a->st_ctim.tv_nsec == b->st_ctim.tv_nsec &&
           owned(b, S_IFREG | 0600);
}

static int policy(int dir, const char *kind)
{
    char text[32];
    struct stat before, after;
    if (fstatat(dir, "auto-port", &before, AT_SYMLINK_NOFOLLOW) ||
        !owned(&before, S_IFREG | 0600) || before.st_size < 5 ||
        before.st_size >= (off_t)sizeof(text))
        return 1;
    int fd = openat(dir, "auto-port", O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return 1;
    int ok = !fstat(fd, &after) && same_file(&before, &after) &&
             read(fd, text, sizeof(text)) == before.st_size &&
             !fstat(fd, &after) && same_file(&before, &after);
    if (close(fd) || !ok ||
        fstatat(dir, "auto-port", &after, AT_SYMLINK_NOFOLLOW) ||
        !same_file(&before, &after))
        return 1;
    size_t n = (size_t)before.st_size;
    if (text[n-1] != '\n' || memchr(text, '\0', n) || memchr(text, '\n', n-1))
        return 1;
    text[n-1] = '\0';
    char *bind = strchr(text, ' ');
    if (bind)
        *bind++ = '\0';
    else
        bind = "auto";
    n = strlen(text);
    if (n < 4 || n > 5 || text[0] == '0' || strspn(text, "0123456789") != n)
        return 1;
    unsigned port = 0;
    for (size_t i = 0; i < n; ++i)
        port = port*10 + text[i]-'0';
    if (port < 1024 || port > 65535)
        return 1;
    if (strcmp(bind,"auto") && strcmp(bind,"eth0") && strcmp(bind,"eth1"))
        return 3;
    return printf("%s %s %s\n", kind, text, bind) < 0 || fflush(stdout) ? 1 : 0;
}

int main(int argc, char **argv)
{
    (void)argv;
    if (argc != 1)
        return 1;
    int root = directory(AT_FDCWD, BASE);
    if (root < 0)
        return 1;
    int rc = 1;
    struct stat s;
    if (!fstatat(root, "native", &s, AT_SYMLINK_NOFOLLOW)) {
        int native = directory(root, "native");
        if (native >= 0) {
            rc = policy(native, "native");
            close(native);
        }
    } else if (errno == ENOENT) {
        rc = policy(root, "base");
    }
    close(root);
    return rc;
}
