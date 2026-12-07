#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

static void failure(const char *message)
{
    fprintf(stderr, "%s\n", message);
    exit(EXIT_FAILURE);
}

static int client(int type, struct in_addr address)
{
    const struct timeval timeout = {3, 0};
    const struct sockaddr_in local = { .sin_family = AF_INET, .sin_addr = address };
    int fd = socket(AF_INET, type | SOCK_CLOEXEC, 0);
    if (fd < 0 || setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) ||
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout)) ||
        bind(fd, (const struct sockaddr *)&local, sizeof(local))) {
        perror("media network fixture socket");
        exit(EXIT_FAILURE);
    }
    return fd;
}

static void check_http(struct sockaddr_in target, struct in_addr source, const char *request, int trusted)
{
    const int fd = client(SOCK_STREAM, source);
    const size_t request_size = strlen(request);
    char content[2048];
    if (connect(fd, (const struct sockaddr *)&target, sizeof(target)))
        failure("The fixture could not establish a TCP connection to the Media listener.");
    ssize_t sent = send(fd, request, request_size, MSG_NOSIGNAL);
    if (sent < 0 && !trusted && (errno == EPIPE || errno == ECONNRESET)) {
        close(fd);
        return;
    }
    if (sent != (ssize_t)request_size)
        failure("The fixture did not send the HTTP request.");
    size_t bytes = 0;
    while (bytes < sizeof(content) - 1) {
        ssize_t got = recv(fd, content + bytes, sizeof(content) - 1 - bytes, 0);
        if (got < 0 && errno == EINTR)
            continue;
        if (got <= 0) {
            if (got < 0 && (trusted || errno != ECONNRESET))
                failure("The Media HTTP listener did not finish responding.");
            break;
        }
        bytes += (size_t)got;
        content[bytes] = '\0';
        if (trusted && bytes > 15 && strstr(content, "urn:schemas-upnp-org:device:MediaServer:1"))
            break;
    }
    close(fd);
    if (trusted && (bytes < 15 || strncmp(content, "HTTP/1.1 200 OK", 15) ||
                    !strstr(content, "urn:schemas-upnp-org:device:MediaServer:1")))
        failure("The trusted source did not receive the Media device description.");
    if (!trusted && bytes)
        failure("The Media HTTP listener responded to the off-subnet source.");
}

static void check_ssdp(struct in_addr address, struct in_addr source, const char *location, int trusted)
{
    const char request[] = "M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
                           "MAN: \"ssdp:discover\"\r\nMX: 1\r\nST: upnp:rootdevice\r\n\r\n";
    struct sockaddr_in group = { .sin_family = AF_INET, .sin_port = htons(1900) };
    struct sockaddr_in sender;
    socklen_t sender_size = sizeof(sender);
    char reply[2048];
    int fd = client(SOCK_DGRAM, source);
    const unsigned char one = 1;
    if (inet_pton(AF_INET, "239.255.255.250", &group.sin_addr) != 1 ||
        setsockopt(fd, IPPROTO_IP, IP_MULTICAST_IF, &address, sizeof(address)) ||
        setsockopt(fd, IPPROTO_IP, IP_MULTICAST_TTL, &one, sizeof(one)) ||
        setsockopt(fd, IPPROTO_IP, IP_MULTICAST_LOOP, &one, sizeof(one)) ||
        sendto(fd, request, sizeof(request) - 1, 0, (const struct sockaddr *)&group, sizeof(group)) !=
            (ssize_t)sizeof(request) - 1) {
        perror("media SSDP fixture multicast");
        exit(EXIT_FAILURE);
    }
    ssize_t got;
    do {
        got = recvfrom(fd, reply, sizeof(reply) - 1, 0, (struct sockaddr *)&sender, &sender_size);
    } while (got < 0 && errno == EINTR);
    const int saved_errno = errno;
    close(fd);
    if (!trusted) {
        if (got >= 0 || (saved_errno != EAGAIN && saved_errno != EWOULDBLOCK))
            failure("The Media SSDP listener did not reject the off-subnet discovery.");
        return;
    }
    if (got <= 15 || sender.sin_family != AF_INET || sender.sin_addr.s_addr != address.s_addr)
        failure("The trusted source did not receive the Media SSDP reply.");
    reply[got] = '\0';
    if (strncmp(reply, "HTTP/1.1 200 OK", 15) || !strstr(reply, location))
        failure("The SSDP reply did not identify this Media HTTP endpoint.");
}

int main(int argc, char **argv)
{
    if (argc != 4)
        failure("Usage: test-media-network MEDIA_IPV4 MEDIA_PORT OFF_SUBNET_IPV4");
    struct sockaddr_in target = { .sin_family = AF_INET };
    struct in_addr foreign;
    char canonical[INET_ADDRSTRLEN], request[128], location[96], *end;
    long port = strtol(argv[2], &end, 10);
    if (!*argv[2] || *end || port < 1024 || port > 65535 ||
        inet_pton(AF_INET, argv[1], &target.sin_addr) != 1 ||
        inet_pton(AF_INET, argv[3], &foreign) != 1 ||
        target.sin_addr.s_addr == foreign.s_addr ||
        !inet_ntop(AF_INET, &target.sin_addr, canonical, sizeof(canonical)))
        failure("Invalid Media network fixture parameters.");
    target.sin_port = htons((unsigned short)port);
    snprintf(request, sizeof(request), "GET /rootDesc.xml HTTP/1.1\r\nHost: %s:%ld\r\n"
             "Connection: close\r\n\r\n", canonical, port);
    snprintf(location, sizeof(location), "http://%s:%ld/rootDesc.xml", canonical, port);
    check_http(target, target.sin_addr, request, 1);
    check_http(target, foreign, request, 0);
    check_ssdp(target.sin_addr, target.sin_addr, location, 1);
    check_ssdp(target.sin_addr, foreign, location, 0);
    puts("PASS isolated Media HTTP and multicast SSDP from trusted IPv4, no reply from off-subnet IPv4");
    return EXIT_SUCCESS;
}
