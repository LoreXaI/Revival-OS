#ifndef REVIVAL_ADMIN_JSON_CGI_H
#define REVIVAL_ADMIN_JSON_CGI_H

#include "observer-exchange.h"
#include "config-protocol.h"

#include <stdio.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>

static const char *status(unsigned char result)
{
    switch (result) {
    case CONFIG_OK: return "200 OK";
    case CONFIG_INVALID: return "400 Bad Request";
    case CONFIG_CONFLICT: return "409 Conflict";
    case CONFIG_UNAVAILABLE: return "503 Service Unavailable";
    case CONFIG_NOT_FOUND: return "404 Not Found";
    case CONFIG_FORBIDDEN: return "403 Forbidden";
    default: return NULL;
    }
}

static int reply(const char *code, const unsigned char *body, size_t size)
{
    printf("Status: %s\r\nContent-Type: application/json; charset=utf-8\r\n"
           "Cache-Control: no-store\r\n\r\n", code);
    fwrite(body, 1, size, stdout);
    return EXIT_SUCCESS;
}

static int error_reply(const char *code, const char *body)
{
    return reply(code, (const unsigned char *)body, strlen(body));
}

static size_t body_length(size_t limit)
{
    const char *length = variable("CONTENT_LENGTH");
    size_t size = 0;
    if (*length < '1' || *length > '9')
        return 0;
    for (const char *digit = length; *digit; digit++) {
        if (*digit < '0' || *digit > '9')
            return 0;
        size = size * 10 + (size_t)(*digit - '0');
        if (size > limit)
            return 0;
    }
    return size;
}

static inline size_t read_body_limit(unsigned char *body, size_t limit)
{
    size_t size = body_length(limit);
    if (fread(body, 1, size, stdin) != size || memchr(body, 0, size))
        return 0;
    return size;
}

static inline size_t read_body(unsigned char *body)
{
    return read_body_limit(body, CONFIG_MAX_BODY);
}

static inline ssize_t exchange(const unsigned char *request, size_t size, unsigned char *response,
                        int seconds)
{
    return observer_exchange(request, size, response, 1 + CONFIG_MAX_REPLY, seconds, native_web());
}

static inline int json_response(const unsigned char *response, ssize_t length, size_t limit)
{
    if (native_web() && length == 1 && response[0] == ADMIN_DENIED)
        return error_reply("401 Unauthorized", "{\"error\":\"session\",\"message\":\"Accedi di nuovo.\"}");
    if (length > 1 && length <= (ssize_t)limit + 1 &&
        !memchr(response + 1, 0, (size_t)length - 1)) {
        const char *code = status(response[0]);
        if (code)
            return reply(code, response + 1, (size_t)length - 1);
    }
    return error_reply("503 Service Unavailable", "{\"error\":\"unavailable\",\"message\":\"Operazione non disponibile.\"}");
}

#endif
