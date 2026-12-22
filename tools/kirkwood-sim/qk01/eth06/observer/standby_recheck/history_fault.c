// SPDX-License-Identifier: GPL-3.0-or-later
// Link-time fixture fault. Only the final history commit fails.
#include <errno.h>
#include <stdlib.h>
#include <string.h>
int __real_rename(const char *, const char *);
int __wrap_rename(const char *from, const char *to)
{
    const char *root = getenv("FIXTURE_HISTORY");
    if (root && !strcmp(to, root)) {
        errno = EIO;
        return -1;
    }
    return __real_rename(from, to);
}
