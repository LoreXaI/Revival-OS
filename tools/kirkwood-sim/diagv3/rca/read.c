// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

/* ARM926 only. Called by retry.sh after synthetic-guest admission. */
static unsigned char buf[4096] __attribute__((aligned(4096)));

int main(int argc, char **argv)
{
    if (argc != 2)
        return 2;
    long block = strtol(argv[1], NULL, 10);
    if (block != 4096 && block != 16352)
        return 3;
    int fd = open("/dev/md0", O_RDONLY | O_DIRECT);
    if (fd < 0 || pread(fd, buf, sizeof(buf), block * 4096) != sizeof(buf)
        || close(fd) || write(1, buf, sizeof(buf)) != sizeof(buf))
        return 4;
    return 0;
}
