// Test-only syscall instrumentation for the ARM926 guest's real algif_hash.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <linux/if_alg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

static __thread int transform = -1, operation = -1;
static __thread unsigned number;

int bind(int fd, const struct sockaddr *addr, socklen_t len)
{
    static int (*real)(int, const struct sockaddr *, socklen_t);
    if (!real) real = dlsym(RTLD_NEXT, "bind");
    if (addr->sa_family == AF_ALG && len == sizeof(struct sockaddr_alg)) {
        struct sockaddr_alg request;
        memcpy(&request, addr, sizeof(request));
        if (!strcmp((const char *)request.salg_name, "mv-sha1")) {
            strcpy((char *)request.salg_name, "sha1-generic");
            int rc = real(fd, (const struct sockaddr *)&request, len);
            if (!rc) transform = fd;
            return rc;
        }
    }
    return real(fd, addr, len);
}

int accept4(int fd, struct sockaddr *addr, socklen_t *len, int flags)
{
    static int (*real)(int, struct sockaddr *, socklen_t *, int);
    if (!real) real = dlsym(RTLD_NEXT, "accept4");
    int rc = real(fd, addr, len, flags);
    if (fd == transform && rc >= 0) { operation = rc; ++number; }
    return rc;
}

static int selected(const char *mode, unsigned index)
{
    const char *test = getenv("LAB_AICH_FAULT");
    return test && number == index && !strcmp(test, mode);
}

ssize_t send(int fd, const void *buf, size_t n, int flags)
{
    static ssize_t (*real)(int, const void *, size_t, int);
    if (!real) real = dlsym(RTLD_NEXT, "send");
    if (fd == operation && selected("send", 3)) {
        errno = EIO;
        return -1;
    }
    return real(fd, buf, n, flags);
}

ssize_t recv(int fd, void *buf, size_t n, int flags)
{
    static ssize_t (*real)(int, void *, size_t, int);
    if (!real) real = dlsym(RTLD_NEXT, "recv");
    ssize_t count = real(fd, buf, n, flags);
    if (fd == operation && count == 20) {
        operation = -1;
        if (selected("short", 3)) return 19;
        if (selected("kat", 1) || selected("mismatch", 2)) ((unsigned char *)buf)[0] ^= 0x80;
        if (selected("pause", 3)) {
            fputs("LAB_AICH_WORK_IN_FLIGHT\n", stderr);
            fflush(stderr);
            usleep(1500000);
        }
    }
    return count;
}
