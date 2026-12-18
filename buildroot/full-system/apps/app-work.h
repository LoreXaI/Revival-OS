/* Read only the manager's fixed marker from the read-only payload bind.
 * The launcher calls this after dropping privileges and before exec. */
#ifndef REVIVAL_APP_WORK_H
#define REVIVAL_APP_WORK_H

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

enum app_background { APP_ORDINARY, APP_BACKGROUND_SERVICE, APP_BACKGROUND_SCANNER };

static enum app_background app_background_scope(const char *marker, uid_t owner)
{
    int fd = open(marker, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return APP_ORDINARY;
    struct stat s;
    char scope[8];
    int valid = !fstat(fd, &s) && S_ISREG(s.st_mode) && s.st_uid == owner &&
                s.st_nlink == 1 && (s.st_mode & 07777) == 0444 && s.st_size == sizeof(scope) &&
                read(fd, scope, sizeof(scope)) == sizeof(scope);
    close(fd);
    if (valid && !memcmp(scope, "service\n", sizeof(scope)))
        return APP_BACKGROUND_SERVICE;
    if (valid && !memcmp(scope, "scanner\n", sizeof(scope)))
        return APP_BACKGROUND_SCANNER;
    return APP_ORDINARY;
}

static void app_background_service(void)
{
    errno = 0;
    int current = getpriority(PRIO_PROCESS, 0);
    if (errno || (current < 5 && setpriority(PRIO_PROCESS, 0, 5))) {
        perror("background service priority unavailable");
        return;
    }
    fprintf(stderr, "background service nice=%d\n", getpriority(PRIO_PROCESS, 0));
}

#endif
