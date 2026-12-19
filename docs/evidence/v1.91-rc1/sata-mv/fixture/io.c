// SPDX-License-Identifier: GPL-2.0-only
/* File-only test on a private scratch filesystem. No overwrite or removal. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { BLOCK = 128 * 1024, MAX_BLOCKS = 8192 };
static uint64_t latency[MAX_BLOCKS];
static unsigned char block[BLOCK] __attribute__((aligned(4096)));

static void fail(const char *msg)
{
    perror(msg);
    exit(1);
}

static uint64_t now(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t))
        fail("clock");
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static int cmp(const void *a, const void *b)
{
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

int main(int argc, char **argv)
{
    if (argc != 4 || (strcmp(argv[1], "create") && strcmp(argv[1], "read")) ||
        (strcmp(argv[2], "a") && strcmp(argv[2], "b")) ||
        strspn(argv[3], "0123456789") != strlen(argv[3])) {
        fprintf(stderr, "usage: io create|read a|b MiB (1..1024)\n");
        return 2;
    }
    unsigned long mib = strtoul(argv[3], NULL, 10);
    if (!mib || mib > 1024)
        return 2;
    unsigned n = mib * 8;
    int create = !strcmp(argv[1], "create");
    const char *path = *argv[2] == 'a' ? "sata-a.bin" : "sata-b.bin";
    struct stat st;
    if (!create && (lstat(path, &st) || !S_ISREG(st.st_mode) || st.st_nlink != 1 ||
                    st.st_size != (off_t)n * BLOCK))
        return 2;
    int fd = open(path, O_NOFOLLOW | O_DIRECT | O_CLOEXEC |
                  (create ? O_CREAT | O_EXCL | O_WRONLY : O_RDONLY), 0600);
    if (fd < 0)
        fail("open");
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_nlink != 1 ||
        st.st_size != (create ? 0 : (off_t)n * BLOCK))
        return 2;

    memset(block, *argv[2], BLOCK);
    uint64_t start = now();
    for (unsigned i = 0; i < n; i++) {
        block[0] = i & 255;
        block[1] = i >> 8;
        uint64_t before = now();
        ssize_t result = create ? write(fd, block, BLOCK) : read(fd, block, BLOCK);
        latency[i] = now() - before;
        if (result != BLOCK) {
            if (result >= 0)
                errno = EIO;
            fail("I/O");
        }
    }
    uint64_t end = now();
    if (create && fsync(fd))
        fail("fsync");
    uint64_t sync_ns = create ? now() - end : 0;
    if (close(fd))
        fail("close");
    qsort(latency, n, sizeof(*latency), cmp);
    printf("%s %s blocks=%u start_ns=%llu elapsed_ns=%llu fsync_ns=%llu",
           argv[1], argv[2], n, (unsigned long long)start,
           (unsigned long long)(end - start), (unsigned long long)sync_ns);
    for (int p = 50; p <= 99; p = p == 50 ? 95 : p + 4)
        printf(" p%d_ns=%llu", p, (unsigned long long)latency[(p * n - 1) / 100]);
    puts("");
    return 0;
}
