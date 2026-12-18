#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <limits.h>
#include <sched.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#include "mountinfo.h"
#include "../../buildroot/full-system/apps/app-work.h"

#if __has_include(<linux/openat2.h>)
#include <linux/openat2.h>
#else
/* Linux 6.12 provides openat2 even with the older Buildroot toolchain headers. */
struct open_how { unsigned long long flags, mode, resolve; };
#define RESOLVE_NO_XDEV 0x01
#define RESOLVE_NO_MAGICLINKS 0x02
#define RESOLVE_NO_SYMLINKS 0x04
#define RESOLVE_BENEATH 0x08
#endif
#if !defined(SYS_openat2) && defined(__arm__)
#define SYS_openat2 (__NR_SYSCALL_BASE + 437)
#endif
#if !defined(SYS_close_range) && defined(__arm__)
#define SYS_close_range (__NR_SYSCALL_BASE + 436)
#endif

#define SERVICE_ID 455
#define JAIL "/run/revival-media/jail"
#define PAYLOAD "/run/revival-apps/media/payload"
#define CATALOG "/var/lib/revival-state/apps/data/media/catalog"
#define CONFIG "/run/revival-media/minidlna.conf"
#ifndef LOG
#define LOG "/run/revival-media/start.log"
#endif
#define LOG_LIMIT (128 * 1024)

static _Noreturn void fail(const char *operation)
{
    perror(operation);
    exit(EXIT_FAILURE);
}

static int open_log(void)
{
    int fd = open(LOG, O_WRONLY | O_APPEND | O_CREAT | O_NOFOLLOW | O_NONBLOCK, 0600);
    struct stat status;
    if (fd >= 0 && (fstat(fd, &status) || !S_ISREG(status.st_mode) ||
                    status.st_uid != geteuid() || status.st_nlink != 1 ||
                    (status.st_mode & 0777) != 0600)) {
        close(fd);
        return -1;
    }
    return fd;
}

static _Noreturn void collect_log(void)
{
    char buffer[4096];
    int log = open_log();
    off_t size = log >= 0 ? lseek(log, 0, SEEK_END) : 0;
    if (size < 0) {
        close(log);
        log = -1;
    }
    for (;;) {
        ssize_t count = read(STDIN_FILENO, buffer, sizeof(buffer));
        if (count < 0 && errno == EINTR)
            continue;
        if (count <= 0)
            _exit(EXIT_SUCCESS);
        /* Keep draining the pipe even if retention becomes unavailable. */
        for (ssize_t offset = 0; log >= 0 && offset < count;) {
            if (size >= LOG_LIMIT) {
                close(log);
                log = rename(LOG, LOG ".1") ? -1 : open_log();
                if (log < 0)
                    break;
                size = 0;
            }
            ssize_t chunk = count - offset;
            if (chunk > LOG_LIMIT - size)
                chunk = LOG_LIMIT - size;
            ssize_t written = write(log, buffer + offset, (size_t)chunk);
            if (written < 0 && errno == EINTR)
                continue;
            if (written <= 0) {
                close(log);
                log = -1;
                break;
            }
            size += written;
            offset += written;
        }
    }
}

static void capture_log(void)
{
    int stream[2];
    if (signal(SIGPIPE, SIG_IGN) == SIG_ERR || pipe2(stream, O_CLOEXEC))
        fail("media log pipe");
    pid_t collector = fork();
    if (collector < 0)
        fail("media log collector");
    if (collector == 0) {
        /* Retain the lifecycle lock until the last output has been drained. */
        if (dup2(stream[0], STDIN_FILENO) < 0 || syscall(SYS_close_range, 1U, 7U, 0U) ||
            syscall(SYS_close_range, 9U, ~0U, 0U))
            _exit(EXIT_FAILURE);
        collect_log();
    }
    close(stream[0]);
    if (dup2(stream[1], STDOUT_FILENO) < 0 || dup2(stream[1], STDERR_FILENO) < 0)
        fail("media log descriptors");
    close(stream[1]);
}

static int pinned(int base, const char *path, unsigned long long resolve)
{
    struct open_how how = { .flags = O_PATH | O_DIRECTORY | O_CLOEXEC,
                            .resolve = resolve | RESOLVE_NO_SYMLINKS | RESOLVE_NO_MAGICLINKS };
    int fd = syscall(SYS_openat2, base, path, &how, sizeof(how));
    if (fd < 0)
        fail("media directory");
    return fd;
}

static unsigned long long mount_id(int fd)
{
    char path[64], line[96];
    snprintf(path, sizeof(path), "/proc/self/fdinfo/%d", fd);
    FILE *file = fopen(path, "re");
    if (!file)
        fail("mount identity");
    unsigned long long id = 0;
    while (fgets(line, sizeof(line), file))
        if (sscanf(line, "mnt_id: %llu", &id) == 1)
            break;
    fclose(file);
    if (!id) {
        errno = EINVAL;
        fail("mount identity");
    }
    return id;
}

static void verify_name(int fd, const char *path)
{
    char link[64], actual[PATH_MAX];
    snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
    ssize_t length = readlink(link, actual, sizeof(actual) - 1);
    if (length < 0)
        fail("media directory identity");
    actual[length] = '\0';
    if (length == sizeof(actual) - 1 || strcmp(actual, path)) {
        errno = ESTALE;
        fail("media directory changed");
    }
}

static bool mount_tree_is_clear(FILE *mounts, const char *path)
{
    char *line = NULL;
    size_t capacity = 0, length = strlen(path);
    bool clear = true;
    while (getline(&line, &capacity, mounts) >= 0) {
        char *save;
        char *name = strtok_r(line, " ", &save);
        for (unsigned field = 1; field < 5 && name; ++field)
            name = strtok_r(NULL, " ", &save);
        if (!name) {
            clear = false;
            break;
        }
        decode_mountpoint(name);
        if (!strncmp(name, path, length) && name[length] == '/') {
            clear = false;
            break;
        }
    }
    free(line);
    return clear && !ferror(mounts);
}

static void verify_no_submounts(const char *path)
{
    FILE *mounts = fopen("/proc/self/mountinfo", "re");
    if (!mounts)
        fail("media mount table");
    bool clear = mount_tree_is_clear(mounts, path);
    fclose(mounts);
    if (!clear) {
        errno = EPERM;
        fail("media directory contains a nested mount");
    }
}

static int open_volume(const char *path)
{
    if (path[0] != '/' || !path[1]) {
        errno = EINVAL;
        fail("media mountpoint");
    }
    int fd = pinned(AT_FDCWD, path, 0);
    verify_name(fd, path);
    int parent = openat(fd, "..", O_PATH | O_DIRECTORY | O_CLOEXEC);
    if (parent < 0)
        fail("media parent");
    struct stat volume, system, state;
    char backing[64];
    if (fstat(fd, &volume) || stat("/", &system) || stat("/var/lib/revival-state", &state))
        fail("media filesystem");
    snprintf(backing, sizeof(backing), "/sys/dev/block/%u:%u", major(volume.st_dev), minor(volume.st_dev));
    if (mount_id(parent) == mount_id(fd) || volume.st_dev == system.st_dev ||
        volume.st_dev == state.st_dev || access(backing, F_OK)) {
        errno = EPERM;
        fail("expected a mounted data filesystem");
    }
    close(parent);
    return fd;
}

static void bind_path(const char *source, const char *target, bool readonly, bool noexec,
                      bool verify_subtree)
{
    unsigned long flags = MS_BIND | MS_REMOUNT | MS_NOSUID | MS_NODEV;
    if (readonly)
        flags |= MS_RDONLY;
    if (noexec)
        flags |= MS_NOEXEC;
    if (mount(source, target, NULL, MS_BIND | (verify_subtree ? MS_REC : 0), NULL))
        fail("media bind mount");
    /* A recursive bind retains any submount that became visible after the
       source check. Audit the clone before it enters the daemon's jail. */
    if (verify_subtree)
        verify_no_submounts(target);
    if (mount(NULL, target, NULL, flags, NULL))
        fail("media bind permissions");
}

int main(int argc, char **argv)
{
    if (geteuid() || argc < 3 || argc > 10)
        return EXIT_FAILURE;
    capture_log();
    struct rlimit cores = {0, 0};
    struct rlimit files = {256, 256};
    if (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) ||
        setrlimit(RLIMIT_CORE, &cores) || setrlimit(RLIMIT_NOFILE, &files))
        fail("media isolation");
    int base = open_volume(argv[1]);
    int folders[8];
    char locations[8][128];
    for (int i = 2; i < argc; ++i) {
        const char *label = strrchr(argv[i], '/');
        label = label ? label + 1 : argv[i];
        if (argv[i][0] == '/' || !*label || strlen(label) > 64 ||
            !strcmp(label, ".") || !strcmp(label, ".."))
            return EXIT_FAILURE;
        int index = i - 2;
        folders[index] = pinned(base, argv[i], RESOLVE_BENEATH | RESOLVE_NO_XDEV);
        snprintf(locations[index], sizeof(locations[index]), JAIL "/media/%d/%s", index + 1, label);
    }
    close(base);

    bind_path(PAYLOAD, JAIL "/app", true, false, false);
    bind_path("/lib", JAIL "/lib", true, false, false);
    bind_path("/usr/lib", JAIL "/usr/lib", true, false, false);
    bind_path(CATALOG, JAIL "/db", false, true, false);
    bind_path(CONFIG, JAIL "/config/minidlna.conf", true, true, false);
    for (int i = 0; i < argc - 2; ++i) {
        char source[48], approved[PATH_MAX];
        int length = snprintf(approved, sizeof(approved), "%s/%s", argv[1], argv[i + 2]);
        if (length < 0 || (size_t)length >= sizeof(approved)) {
            errno = ENAMETOOLONG;
            fail("media directory");
        }
        verify_name(folders[i], approved);
        verify_no_submounts(approved);
        snprintf(source, sizeof(source), "/proc/self/fd/%d", folders[i]);
        bind_path(source, locations[i], true, true, true);
        verify_name(folders[i], approved);
        close(folders[i]);
    }

    /* FD 8 holds the lifecycle lock until the last engine child exits. */
    if (syscall(SYS_close_range, 3U, 7U, 0U) || syscall(SYS_close_range, 9U, ~0U, 0U) ||
        chroot(JAIL) || chdir("/") || setgroups(0, NULL) ||
        setresgid(SERVICE_ID, SERVICE_ID, SERVICE_ID) ||
        setresuid(SERVICE_ID, SERVICE_ID, SERVICE_ID) ||
        prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
        fail("media service user");
    for (int i = 0; i < argc - 2; ++i)
        if (access(locations[i] + sizeof(JAIL) - 1, R_OK | X_OK))
            fail("media library permissions");

    enum app_background scope = app_background_scope("/app/.background", 0);
    if (scope == APP_BACKGROUND_SERVICE)
        app_background_service();
    char *const command[] = { "minidlnad", "-S", "-f", "/config/minidlna.conf",
                              "-P", "/tmp/minidlna.pid", NULL };
    char *const environment[] = { "HOME=/db", "PATH=/app/bin", "LD_LIBRARY_PATH=/app/lib",
                                  "TMPDIR=/tmp", "LC_ALL=C",
                                  scope == APP_BACKGROUND_SCANNER ? "REVIVAL_SCANNER=background" : NULL, NULL };
    execve("/app/bin/minidlnad", command, environment);
    fail("ReadyMedia");
}
