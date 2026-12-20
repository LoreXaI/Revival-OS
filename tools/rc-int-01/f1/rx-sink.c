/* SPDX-License-Identifier: GPL-3.0-or-later */
/* One bounded RX fixture in a private tmpfs directory. */
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>

static void fail(const char *reason)
{
    perror(reason);
    exit(EXIT_FAILURE);
}

static unsigned long number(const char *text, unsigned long minimum, unsigned long maximum)
{
    char *end;
    unsigned long value;

    errno = 0;
    value = strtoul(text, &end, 10);
    if (text[0] < '0' || text[0] > '9' || errno || *end ||
        value < minimum || value > maximum) {
        fprintf(stderr, "Bad port or byte count\n");
        exit(EXIT_FAILURE);
    }
    return value;
}

static int listen_on(const struct sockaddr_in *address)
{
    int fd = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);

    if (fd < 0 ||
        bind(fd, (const struct sockaddr *)address, sizeof(*address)) ||
        listen(fd, 1))
        fail("listen");
    return fd;
}

static int accept_peer(int listener, struct in_addr expected)
{
    for (;;) {
        struct sockaddr_in peer;
        socklen_t address_size = sizeof(peer);
        int fd = accept(listener, (struct sockaddr *)&peer, &address_size);

        if (fd < 0) {
            if (errno == EINTR)
                continue;
            fail("accept");
        }
        if (address_size == sizeof(peer) && peer.sin_family == AF_INET &&
            peer.sin_addr.s_addr == expected.s_addr)
            return fd;
        close(fd);
    }
}

static unsigned char *prepare_file(size_t bytes)
{
    struct stat status;
    struct statfs filesystem;
    unsigned char *data;
    int fd, result;

    if (stat(".", &status) || statfs(".", &filesystem))
        fail("working directory");
    if (status.st_uid != geteuid() || (status.st_mode & 0777) != 0700 ||
        filesystem.f_type != TMPFS_MAGIC) {
        fprintf(stderr, "The fixture requires a private 0700 tmpfs directory\n");
        exit(EXIT_FAILURE);
    }
    fd = open("received.bin", O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0)
        fail("create fixture");
    result = posix_fallocate(fd, 0, (off_t)bytes);
    if (result) {
        errno = result;
        fail("reserve fixture");
    }
    data = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (data == MAP_FAILED)
        fail("map fixture");
    close(fd);
    return data;
}

static ssize_t receive(int fd, void *data, size_t size)
{
    ssize_t count;

    do {
        count = recv(fd, data, size, 0);
    } while (count < 0 && errno == EINTR);
    if (count < 0)
        fail("receive fixture");
    return count;
}

int main(int argc, char **argv)
{
    struct sockaddr_in address = {.sin_family = AF_INET};
    struct in_addr expected;
    unsigned char *data, extra;
    size_t bytes, done = 0;
    int listener, fd;

    if (argc != 5 ||
        inet_pton(AF_INET, argv[1], &address.sin_addr) != 1 ||
        inet_pton(AF_INET, argv[2], &expected) != 1 ||
        address.sin_addr.s_addr == htonl(INADDR_ANY) ||
        expected.s_addr == htonl(INADDR_ANY)) {
        fprintf(stderr, "Usage: rx-sink LOCAL_IPV4 PEER_IPV4 PORT BYTES\n");
        return EXIT_FAILURE;
    }
    address.sin_port = htons(number(argv[3], 1024, 65535));
    bytes = number(argv[4], 1, 128 * 1024 * 1024);
    alarm(120);
    data = prepare_file(bytes);
    listener = listen_on(&address);
    puts("READY");
    fflush(stdout);
    fd = accept_peer(listener, expected);
    close(listener);
    while (done < bytes) {
        size_t remaining = bytes - done;
        ssize_t count = receive(fd, data + done, remaining > 65536 ? 65536 : remaining);

        if (!count) {
            fprintf(stderr, "Short fixture: %zu/%zu bytes\n", done, bytes);
            return EXIT_FAILURE;
        }
        done += (size_t)count;
    }
    if (receive(fd, &extra, sizeof(extra)) != 0) {
        fprintf(stderr, "Fixture contains extra bytes after %zu\n", done);
        return EXIT_FAILURE;
    }
    close(fd);
    if (munmap(data, bytes))
        fail("unmap fixture");
    printf("COMPLETE %zu\n", done);
    return EXIT_SUCCESS;
}
