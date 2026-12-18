#ifndef REVIVAL_WORK_CLASS_H
#define REVIVAL_WORK_CLASS_H

#include <errno.h>
#include <sys/resource.h>

/* Ordinary inherits. Background is a one-way change for an isolated
 * launcher after privilege drop. Never adjust a shared worker or parent. */
static inline int revival_background(void)
{
    errno = 0;
    int current = getpriority(PRIO_PROCESS, 0);
    if (errno)
        return -1;
    return current < 5 ? setpriority(PRIO_PROCESS, 0, 5) : 0;
}

#endif
