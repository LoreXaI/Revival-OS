#define _GNU_SOURCE
#include <grp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/types.h>
#include <unistd.h>

#include "../../buildroot/full-system/apps/app-work.h"

#define AMULE_UID 454
#define AMULE_GID 454
#define JAIL "/run/revival-amule/jail"

int main(int argc, char **argv)
{
    if (getuid() != 0 || geteuid() != 0 || argc < 2)
        return EXIT_FAILURE;
    const char *path = NULL;
    if (!strcmp(argv[1], "amuled"))
        path = "/app/bin/amuled";
    else if (!strcmp(argv[1], "amuleapi"))
        path = "/app/bin/amuleapi";
    else if (!strcmp(argv[1], "configure") && argc == 2)
        path = "/bin/busybox";
    if (!path)
        return EXIT_FAILURE;

    struct rlimit cores = {0, 0};
    struct rlimit files = {1024, 1024};
    pid_t parent = getppid();
    if (parent <= 1 || setrlimit(RLIMIT_CORE, &cores) ||
        setrlimit(RLIMIT_NOFILE, &files) || chroot(JAIL) || chdir("/") ||
        setgroups(0, NULL) || setresgid(AMULE_GID, AMULE_GID, AMULE_GID) ||
        setresuid(AMULE_UID, AMULE_UID, AMULE_UID) ||
        prctl(PR_SET_PDEATHSIG, SIGTERM, 0, 0, 0) || getppid() != parent ||
        prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)) {
        perror("aMule isolation");
        return EXIT_FAILURE;
    }

    char *const env[] = {"PATH=/app/bin:/bin", "HOME=/state", "TMPDIR=/tmp",
                         "LC_ALL=C", "LD_LIBRARY_PATH=/app/lib", NULL};
    if (!strcmp(argv[1], "configure")) {
        char *const command[] = {"busybox", "sh", "/etc/configure", NULL};
        execve(path, command, env);
    } else {
        if (app_background_scope("/app/.background", 0) == APP_BACKGROUND_SERVICE)
            app_background_service();
        execve(path, argv + 1, env);
    }
    perror(path);
    return EXIT_FAILURE;
}
