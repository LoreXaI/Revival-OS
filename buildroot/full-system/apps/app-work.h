/* Read only the manager's fixed marker from the read-only payload bind.
 * The launcher calls this after dropping privileges and before exec. */
#ifndef REVIVAL_APP_WORK_H
#define REVIVAL_APP_WORK_H

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "../workload/work-class.h"

enum app_background { APP_ORDINARY, APP_BACKGROUND_SERVICE, APP_BACKGROUND_SCANNER };

#define APP_SERVICE_MARKER "service\n"
#define APP_SCANNER_MARKER "scanner\n"

/* Manager and launcher share the exact on-disk vocabulary. */
static inline const char *app_work_marker(enum app_background scope)
{
    return scope == APP_BACKGROUND_SERVICE ? APP_SERVICE_MARKER :
           scope == APP_BACKGROUND_SCANNER ? APP_SCANNER_MARKER : NULL;
}

static inline enum app_background app_background_scope(const char *marker, uid_t owner)
{
    int fd = open(marker, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return APP_ORDINARY;
    struct stat s;
    char scope[sizeof(APP_SERVICE_MARKER) - 1];
    int valid = !fstat(fd, &s) && S_ISREG(s.st_mode) && s.st_uid == owner &&
                s.st_nlink == 1 && (s.st_mode & 07777) == 0444 && s.st_size == sizeof(scope) &&
                read(fd, scope, sizeof(scope)) == sizeof(scope);
    close(fd);
    if (valid && !memcmp(scope, APP_SERVICE_MARKER, sizeof(scope)))
        return APP_BACKGROUND_SERVICE;
    if (valid && !memcmp(scope, APP_SCANNER_MARKER, sizeof(scope)))
        return APP_BACKGROUND_SCANNER;
    return APP_ORDINARY;
}

static inline void app_background_service(void)
{
    if (revival_background() < 0) {
        perror("background service priority unavailable");
        return;
    }
    errno = 0;
    int effective = getpriority(PRIO_PROCESS, 0);
    if (errno)
        perror("background service priority unknown");
    else
        fprintf(stderr, "background service nice=%d\n", effective);
}

/* Only a launcher that knows the scanner boundary consumes that scope. */
static inline enum app_background app_apply_work(const char *marker, uid_t owner)
{
    enum app_background scope = app_background_scope(marker, owner);
    if (scope == APP_BACKGROUND_SERVICE)
        app_background_service();
    return scope;
}

#endif
