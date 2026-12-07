#ifndef REVIVAL_MEDIA_MOUNTINFO_H
#define REVIVAL_MEDIA_MOUNTINFO_H

#include <string.h>

static void decode_mountpoint(char *path)
{
    char *dest = path;
    for (const char *src = path; *src; ++src) {
        if (*src == '\\' && strspn(src + 1, "01234567") >= 3) {
            unsigned byte = (src[1] - '0') * 64 + (src[2] - '0') * 8 + src[3] - '0';
            if (byte == ' ' || byte == '\t' || byte == '\n' || byte == '\\') {
                *dest++ = (char)byte;
                src += 3;
                continue;
            }
        }
        *dest++ = *src;
    }
    *dest = '\0';
}

#endif
