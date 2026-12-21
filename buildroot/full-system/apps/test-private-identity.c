/* QEMU-only checks against a disposable known file. Never installed. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <limits.h>
#include <pwd.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include "app-identity.h"

static bool denied(const char *path, int flags)
{
    int fd = open(path, flags);
    if (fd < 0) return errno == EACCES;
    close(fd);
    return false;
}

/* On a writable parent, prove the ordinary account can rename and remove
 * its own sibling. Require the reserved directory to stay at the same inode. */
static bool parent_operations(void)
{
    const char *path = "/srv/revival/data/.revival:private";
    struct stat s, again;
    if (chdir("/srv/revival/data") || mkdir("ordinary-dir", 0700) ||
        rename("ordinary-dir", "renamed-dir") || rmdir("renamed-dir") ||
        lstat(path, &s) || s.st_uid || s.st_gid != 457 || (s.st_mode & 07777) != 0710 ||
        !denied(path, O_RDONLY | O_DIRECTORY)) return false;
    errno = 0;
    if (!rename(path, "unexpected-move") || errno != EPERM) return false;
    errno = 0;
    if (!rmdir(path) || errno != EPERM) return false;
    return !lstat(path, &again) && s.st_ino == again.st_ino && s.st_dev == again.st_dev;
}

static int check(const char *path, uid_t user, gid_t group, gid_t member, bool in_jail, bool parent)
{
    int fd = open(path, O_RDONLY);
    if (fd < 3) return 1;
    if (setgroups(1, &member)) return 2;
    if (in_jail) {
        const char *lock = user == 455 ? "/run/fixture-media.lock" : NULL;
        if (lock) {
            int held = open(lock, O_RDWR | O_CREAT | O_EXCL, 0600);
            if (held < 0 || held == fd || fd == 8 || dup2(held, 8) < 0) return 8;
            if (held != 8) close(held);
        }
        if (app_enter_service("/run/test-app", user, group, lock) ||
            (lock && fcntl(8, F_GETFD) < 0) ||
            getuid() != user || getgid() != group || getgroups(0, NULL) ||
            prctl(PR_GET_NO_NEW_PRIVS, 0, 0, 0, 0) != 1 ||
            fcntl(fd, F_GETFD) != -1 || errno != EBADF) return 3;
        return open(path, O_RDONLY) == -1 && errno == ENOENT ? 0 : 4;
    }
    close(fd);
    if (setresgid(group, group, group) || setresuid(user, user, user)) return 5;
    if (parent && !parent_operations()) { perror("parent operations"); return 7; }
    return denied(path, O_RDONLY) && denied(path, O_WRONLY) ? 0 : 6;
}

int main(int argc, char **argv)
{
    if (argc != 2 || getuid()) return 1;
    struct passwd *pw = getpwnam("revival");
    if (!pw) return 2;
    uid_t service = pw->pw_uid;
    gid_t group = pw->pw_gid;
    struct stat s;
    if (lstat(argv[1], &s) || !S_ISREG(s.st_mode) || s.st_uid < 3000 || s.st_gid < 3101)
        return 3;
    if (mkdir("/run/test-app", 0755) || chmod("/run/test-app", 0755)) return 4;
    if (app_enter_service("/run/test-app", 987, 457, NULL) != -1 || errno != EINVAL) return 7;
    if (app_enter_service("/run/test-app", s.st_uid, s.st_gid, NULL) != -1 || errno != EINVAL) return 5;
    struct subject { uid_t uid; gid_t gid; bool jailed; } subjects[] = {
        {service, group, false}, {s.st_uid, 65534, false},
        {454, 454, false}, {455, 455, false}, {456, 456, false}, {987, 987, false},
        {454, 454, true}, {455, 455, true}, {987, 987, true}
    };
    for (size_t i = 0; i < sizeof(subjects)/sizeof(*subjects); ++i) {
        struct subject p = subjects[i];
        pid_t child = fork();
        if (child == 0) _exit(check(argv[1], p.uid, p.gid, s.st_gid, p.jailed, i == 0));
        int status = 0;
        if (child < 0 || waitpid(child, &status, 0) != child || !WIFEXITED(status) || WEXITSTATUS(status)) {
            fprintf(stderr, "identity check failed at %zu rc=%d\n", i, WEXITSTATUS(status));
            return 10 + (int)i;
        }
    }
    return rmdir("/run/test-app") ? 6 : 0;
}
