#define _GNU_SOURCE
#include "observer-exchange.h"

#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>
#include <unistd.h>

struct request {
    const char *name;
    unsigned char operation;
};

static const struct request statuses[] = {
    {"", ADMIN_CAPABILITIES},
    {"service=smb", ADMIN_SMB_STATUS},
    {"service=nfs", ADMIN_NFS_STATUS},
    {"service=rtorrent", ADMIN_RTORRENT_STATUS},
};

static const struct request actions[] = {
    {"\"smb.start\"", ADMIN_SMB_START}, {"\"smb.stop\"", ADMIN_SMB_STOP},
    {"\"nfs.start\"", ADMIN_NFS_START}, {"\"nfs.stop\"", ADMIN_NFS_STOP},
    {"\"rtorrent.start\"", ADMIN_RTORRENT_START}, {"\"rtorrent.stop\"", ADMIN_RTORRENT_STOP},
    {"\"logs.snapshot\"", ADMIN_LOG_SNAPSHOT},
};

static int reply(const char *status, const char *result)
{
    printf("Status: %s\r\nContent-Type: application/json\r\nCache-Control: no-store\r\n\r\n"
           "{\"result\":\"%s\"}\n", status, result);
    return EXIT_SUCCESS;
}

static unsigned char action(void)
{
    if (!admin_json_origin() || *variable("QUERY_STRING"))
        return 0;

    const char *length = variable("CONTENT_LENGTH");
    char *end;
    unsigned long size = strtoul(length, &end, 10);
    char body[32];
    if (length[0] < '1' || length[0] > '9' || *end || size >= sizeof(body) ||
        fread(body, 1, size, stdin) != size || memchr(body, 0, size))
        return 0;
    body[size] = '\0';
    for (size_t i = 0; i < sizeof(actions) / sizeof(*actions); i++) {
        if (!strcmp(body, actions[i].name))
            return actions[i].operation;
    }
    return 0;
}

static unsigned char invoke(unsigned char operation)
{
    const unsigned char message[] = {ADMIN_VERSION, operation};
    unsigned char result = 0;
    return observer_exchange(message, sizeof(message), &result, sizeof(result), 30, native_web()) == 1
        ? result : 0;
}

int main(void)
{
    if (!browser_authorized())
        return reply("403 Forbidden", "denied");

    const char *method = variable("REQUEST_METHOD");
    unsigned char operation = 0;
    if (!strcmp(method, "GET")) {
        const char *query = variable("QUERY_STRING");
        for (size_t i = 0; i < sizeof(statuses) / sizeof(*statuses); i++) {
            if (!strcmp(query, statuses[i].name)) {
                operation = statuses[i].operation;
                break;
            }
        }
    } else if (!strcmp(method, "POST")) {
        operation = action();
    } else {
        return reply("405 Method Not Allowed", "invalid");
    }
    if (!operation)
        return reply("400 Bad Request", "invalid");

    switch (invoke(operation)) {
    case ADMIN_OK: return reply("200 OK", "ok");
    case ADMIN_NOT_READY: return reply("200 OK", "not-ready");
    case ADMIN_FAILED: return reply("409 Conflict", "failed");
    case ADMIN_DENIED: return reply(native_web() ? "401 Unauthorized" : "403 Forbidden", "denied");
    default: return reply("503 Service Unavailable", "unavailable");
    }
}
