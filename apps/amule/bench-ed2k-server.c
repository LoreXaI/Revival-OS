/* Lab-only eD2k login responder. Peers exchange the actual file directly. */
#include <arpa/inet.h>
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

static int read_all(int fd, void *target, size_t remaining)
{
    unsigned char *cursor = target;
    while (remaining) {
        ssize_t size = read(fd, cursor, remaining);
        if (size <= 0)
            return -1;
        cursor += size;
        remaining -= (size_t)size;
    }
    return 0;
}

static void handle(int fd, struct in_addr peer)
{
    unsigned char frame[6];
    unsigned char buffer[8192];
    while (read_all(fd, frame, sizeof(frame)) == 0) {
        uint32_t length;
        memcpy(&length, frame + 1, sizeof(length));
        if (!length || length > sizeof(buffer) + 1 ||
            read_all(fd, buffer, length - 1) != 0)
            return;
        if (frame[0] == 0xe3 && frame[5] == 0x01) {
            unsigned char login[] = {0xe3, 5, 0, 0, 0, 0x40, 0, 0, 0, 0};
            memcpy(login + 6, &peer.s_addr, sizeof(peer.s_addr));
            if (write(fd, login, sizeof(login)) != sizeof(login))
                return;
        }
    }
}

int main(void)
{
    struct sockaddr_in local = {.sin_family = AF_INET, .sin_port = htons(4661)};
    if (inet_pton(AF_INET, "10.77.0.3", &local.sin_addr) != 1)
        return 1;
    int server = socket(AF_INET, SOCK_STREAM, 0);
    if (server < 0 || bind(server, (struct sockaddr *)&local, sizeof(local)) || listen(server, 8)) {
        perror("lab eD2k listen");
        return 1;
    }
    signal(SIGCHLD, SIG_IGN);
    signal(SIGPIPE, SIG_IGN);
    for (;;) {
        struct sockaddr_in peer;
        socklen_t length = sizeof(peer);
        int client = accept(server, (struct sockaddr *)&peer, &length);
        if (client < 0) {
            if (errno == EINTR)
                continue;
            return 1;
        }
        if (fork() == 0) {
            close(server);
            handle(client, peer.sin_addr);
            _exit(0);
        }
        close(client);
    }
}
