#ifndef REVIVAL_AMULE_COMPLETED_FILE_H
#define REVIVAL_AMULE_COMPLETED_FILE_H

#include <inttypes.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/xattr.h>

#define AMULE_COMPLETED_ATTRIBUTE "user.revival.amule-completed"
enum { COMPLETED_RECORD_MAX = NAME_MAX + 96 };

static inline bool completed_name(const char *name)
{
    size_t size = strlen(name);
    if (!size || size > NAME_MAX || *name == '.' || strchr(name, '/'))
        return false;
    for (size_t i = 0; i < size; i++)
        if ((unsigned char)name[i] < ' ' || name[i] == 127)
            return false;
    return !(size >= 5 && !strcasecmp(name + size - 5, ".part")) &&
           !(size >= 9 && !strcasecmp(name + size - 9, ".part.met"));
}

static inline int completed_record(char record[COMPLETED_RECORD_MAX], const char *name, const struct stat *st)
{
    if (!completed_name(name) || !S_ISREG(st->st_mode) || st->st_nlink != 1 || st->st_size <= 0)
        return -1;
    int len = snprintf(record, COMPLETED_RECORD_MAX, "1 %" PRIuMAX " %" PRIuMAX " %" PRIdMAX " %ld\n%s",
                       (uintmax_t)st->st_ino, (uintmax_t)st->st_size,
                       (intmax_t)st->st_mtim.tv_sec, st->st_mtim.tv_nsec, name);
    return len > 0 && len < COMPLETED_RECORD_MAX ? len : -1;
}

static inline bool completed_marked(int fd, const char *name, const struct stat *st)
{
    char expected[COMPLETED_RECORD_MAX], actual[COMPLETED_RECORD_MAX];
    int len = completed_record(expected, name, st);
    return len > 0 && fgetxattr(fd, AMULE_COMPLETED_ATTRIBUTE, actual, sizeof(actual)) == len &&
           !memcmp(expected, actual, (size_t)len);
}

#endif
