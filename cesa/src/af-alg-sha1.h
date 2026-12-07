#ifndef REVIVAL_AF_ALG_SHA1_H
#define REVIVAL_AF_ALG_SHA1_H

#include <errno.h>
#include <linux/if_alg.h>
#include <stddef.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

enum { SHA1_BYTES = 20 };

static int af_alg_sha1_open(const char *driver)
{
    struct sockaddr_alg address = {.salg_family = AF_ALG, .salg_type = "hash"};
    size_t length = strlen(driver);
    if (!length || length >= sizeof(address.salg_name)) {
        errno = EINVAL;
        return -1;
    }
    memcpy(address.salg_name, driver, length + 1);
    int fd = socket(AF_ALG, SOCK_SEQPACKET, 0);
    if (fd < 0)
        return -1;
    if (bind(fd, (const struct sockaddr *)&address, sizeof(address)) < 0) {
        int error = errno;
        close(fd);
        errno = error;
        return -1;
    }
    return fd;
}

static int af_alg_sha1_send(int operation, const void *data, size_t bytes, int more)
{
    ssize_t written;
    do {
        written = send(operation, data, bytes, more ? MSG_MORE : 0);
    } while (written < 0 && errno == EINTR);
    if (written == (ssize_t)bytes)
        return 0;
    if (written >= 0)
        errno = EIO;
    return -1;
}

static int af_alg_sha1_receive(int operation, unsigned char digest[SHA1_BYTES])
{
    ssize_t received;
    do {
        received = recv(operation, digest, SHA1_BYTES, MSG_TRUNC);
    } while (received < 0 && errno == EINTR);
    if (received == SHA1_BYTES)
        return 0;
    if (received >= 0)
        errno = EIO;
    return -1;
}

#endif
