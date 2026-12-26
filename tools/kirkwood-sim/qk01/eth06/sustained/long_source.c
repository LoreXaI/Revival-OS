/* SPDX-License-Identifier: GPL-3.0-or-later
 * ETH-06 F3.4. Reproduce the ARM926 sparse object's bytes using sequential I/O.
 * The caller supplies an exclusively created regular file via fd 1, owns
 * admission, supervision, digest, publication and removal even on failure.
 */
#define _FILE_OFFSET_BITS 64
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <unistd.h>

#define SIZE UINT64_C(4296015872)
#define HALF UINT64_C(65536)
static const uint64_t edges[] = {2000000000, UINT64_C(1)<<31, UINT64_C(1)<<32};
static unsigned char chunk[65536];

static int emit(const void *src, size_t count)
{
    const unsigned char *p = src;
    while (count) {
        ssize_t n = write(STDOUT_FILENO, p, count);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return -1;
        p += n;
        count -= (size_t)n;
    }
    return 0;
}

static int fill(unsigned char value, uint64_t count)
{
    memset(chunk, value, sizeof(chunk));
    while (count) {
        size_t n = count < sizeof(chunk) ? (size_t)count : sizeof(chunk);
        if (emit(chunk, n))
            return -1;
        count -= n;
    }
    return 0;
}

int main(int argc, char **argv)
{
    (void)argv;
    const int fd = STDOUT_FILENO;
    struct stat before, after;
    int flags = fcntl(fd, F_GETFL);
    if (argc != 1 || flags < 0 || (flags & O_ACCMODE) == O_RDONLY ||
        (flags & O_APPEND) || fstat(fd, &before) || !S_ISREG(before.st_mode) ||
        before.st_nlink != 1 || before.st_size != 0 ||
        lseek(fd, 0, SEEK_CUR) != 0)
        return 2;

    uint64_t pos = 0;
    for (size_t i = 0; i < sizeof(edges)/sizeof(edges[0]); i++) {
        const unsigned char tag[] = {'E','D','G','E','-',(unsigned char)('0'+i)};
        unsigned char value = (unsigned char)('1'+i);
        if (fill(0, edges[i]-HALF-pos) || fill(value, HALF) ||
            emit(tag, sizeof(tag)) || fill(value, HALF-sizeof(tag)))
            return 3;
        pos = edges[i]+HALF;
    }
    if (fill(0, SIZE-pos) || fsync(fd))
        return 4;
    if (fstat(fd, &after) || after.st_dev != before.st_dev ||
        after.st_ino != before.st_ino || after.st_nlink != 1 ||
        after.st_size != (off_t)SIZE || after.st_blocks < (blkcnt_t)(SIZE/512))
        return 5;
    return close(fd) ? 6 : 0;
}
