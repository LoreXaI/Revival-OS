/* Test-only allocator sampler for the ARM daemon under QEMU user. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <malloc.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static void *sample(void *argument) {
    const char *directory = argument;
    int dir = open(directory, O_RDONLY | O_CLOEXEC | O_DIRECTORY);
    if (dir < 0)
        return NULL;
    for (;;) {
        if (unlinkat(dir, "request", 0) == 0) {
            struct mallinfo2 counters = mallinfo2();
            int fd = openat(dir, "allocations", O_WRONLY | O_CLOEXEC | O_CREAT | O_APPEND, 0600);
            if (fd >= 0) {
                dprintf(fd, "%zu %zu\n", counters.uordblks, counters.hblkhd);
                close(fd);
            }
        }
        usleep(30000);
    }
    return NULL;
}

__attribute__((constructor))
static void start_sampler(void) {
    char *dir = getenv("REVIVAL_TEST_ALLOCATIONS");
    pthread_t thread;
    if (dir && pthread_create(&thread, NULL, sample, dir) == 0)
        pthread_detach(thread);
}
