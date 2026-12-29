// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>

static unsigned char buf[128*1024] __attribute__((aligned(4096)));

int main(void)
{
    int src = open("/mnt/payload", O_RDONLY);
    int dst = open("/tmp/data/direct", O_WRONLY | O_DIRECT | O_DSYNC |
                   O_CREAT | O_EXCL, 0600);
    if (src < 0 || dst < 0)
        return 1;
    for (int i = 0; i < 64; ++i) {
        if (read(src, buf, sizeof(buf)) != sizeof(buf) ||
            write(dst, buf, sizeof(buf)) != sizeof(buf))
            return 2;
    }
    if (read(src, buf, 1) != 0 || fsync(dst) || close(dst) || close(src))
        return 3;
    puts("DIRECT-8-MiB");
    return 0;
}
