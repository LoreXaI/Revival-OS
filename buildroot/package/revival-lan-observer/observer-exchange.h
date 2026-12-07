#ifndef REVIVAL_OBSERVER_EXCHANGE_H
#define REVIVAL_OBSERVER_EXCHANGE_H

#include "admin-auth.h"
#include "web-session.h"

#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>

static inline bool native_web(void)
{
    return geteuid() != 0 && !strcmp(variable("REVIVAL_WEB_AUTH"), "1");
}

static inline bool native_token(unsigned char token[WEB_TOKEN_SIZE])
{
    const char *cookie = variable("HTTP_COOKIE");
    const char name[] = WEB_COOKIE "=";
    bool found = false;
    if (strlen(cookie) > 4096)
        return false;
    while (*cookie) {
        cookie += strspn(cookie, " \t;");
        size_t length = strcspn(cookie, ";");
        if (length >= sizeof(name) - 1 && !memcmp(cookie, name, sizeof(name) - 1)) {
            const char *value = cookie + sizeof(name) - 1;
            if (found || length != sizeof(name) - 1 + WEB_TOKEN_SIZE ||
                !web_hex(value, WEB_TOKEN_SIZE))
                return false;
            memcpy(token, value, WEB_TOKEN_SIZE);
            found = true;
        }
        cookie += length;
    }
    return found;
}

static inline bool browser_authorized(void)
{
    unsigned char token[WEB_TOKEN_SIZE];
    return native_web() ? native_token(token) : admin_certificate();
}

static inline ssize_t observer_exchange_fd(const unsigned char *request, size_t size,
                                           void *response, size_t capacity, int seconds,
                                           bool native_dispatch, int upload)
{
    unsigned char native[WEB_HEADER] = {WEB_VERSION, WEB_DISPATCH};
    if (native_dispatch && !native_token(native + 2))
        return -1;
    int fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd < 0)
        return -1;
    struct iovec parts[2] = {
        {native, sizeof(native)}, {(void *)request, size},
    };
    struct msghdr message = {.msg_iov = parts + !native_dispatch, .msg_iovlen = native_dispatch ? 2 : 1};
    union {
        struct cmsghdr align;
        unsigned char data[CMSG_SPACE(sizeof(upload))];
    } ancillary = {0};
    if (upload >= 0) {
        message.msg_control = ancillary.data;
        message.msg_controllen = sizeof(ancillary.data);
        struct cmsghdr *header = CMSG_FIRSTHDR(&message);
        header->cmsg_len = CMSG_LEN(sizeof(upload));
        header->cmsg_level = SOL_SOCKET;
        header->cmsg_type = SCM_RIGHTS;
        memcpy(CMSG_DATA(header), &upload, sizeof(upload));
    }
    struct sockaddr_un address = {.sun_family = AF_UNIX, .sun_path = ADMIN_SOCKET};
    struct timeval timeout = {.tv_sec = seconds};
    ssize_t length = -1;
    if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) == 0 &&
        connect(fd, (struct sockaddr *)&address, sizeof(address)) == 0 &&
        fcntl(fd, F_SETFL, 0) == 0 &&
        sendmsg(fd, &message, MSG_DONTWAIT | MSG_NOSIGNAL) == (ssize_t)(size + (native_dispatch ? WEB_HEADER : 0)))
        length = recv(fd, response, capacity, MSG_TRUNC);
    explicit_bzero(native, sizeof(native));
    close(fd);
    return length;
}

static inline ssize_t observer_exchange(const unsigned char *request, size_t size,
                                        void *response, size_t capacity, int seconds,
                                        bool native_dispatch)
{
    return observer_exchange_fd(request, size, response, capacity, seconds, native_dispatch, -1);
}
#endif
