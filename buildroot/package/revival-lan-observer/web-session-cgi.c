#define _GNU_SOURCE
#include "admin-json-cgi.h"

#include <arpa/inet.h>

#ifndef WEB_TELEMETRY
#define WEB_TELEMETRY "/usr/libexec/revival-observer/telemetry.cgi"
#endif

static unsigned char session_action(void)
{
    const char *method = variable("REQUEST_METHOD");
    const char *query = variable("QUERY_STRING");
    if (!strcmp(method, "GET") && !*query)
        return WEB_STATUS;
    if (strcmp(method, "POST") || !admin_json_origin())
        return 0;
    if (!strcmp(query, "action=login")) return WEB_LOGIN;
    if (!strcmp(query, "action=logout")) return WEB_LOGOUT;
    if (!strcmp(query, "action=password")) return WEB_PASSWORD;
    return 0;
}

static int session_reply(unsigned char action, const struct web_reply *result)
{
    if (result->result == WEB_OK) {
        size_t name = strnlen(result->user, sizeof(result->user));
        if (name > WEB_NAME_SIZE || (name && strspn(result->user, "abcdefghijklmnopqrstuvwxyz0123456789_-") != name))
            return error_reply("503 Service Unavailable", "{\"error\":\"reply\"}");
        if (action == WEB_LOGIN && (!name || !web_hex(result->token, WEB_TOKEN_SIZE) ||
            result->token[WEB_TOKEN_SIZE]))
            return error_reply("503 Service Unavailable", "{\"error\":\"reply\"}");

        printf("Status: 200 OK\r\nContent-Type: application/json; charset=utf-8\r\nCache-Control: no-store\r\n");
        if (action == WEB_LOGIN)
            printf("Set-Cookie: " WEB_COOKIE "=%s; Path=/; Secure; HttpOnly; SameSite=Strict\r\n", result->token);
        else if (action == WEB_LOGOUT || action == WEB_PASSWORD)
            printf("Set-Cookie: " WEB_COOKIE "=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict\r\n");
        if (name)
            printf("\r\n{\"authenticated\":true,\"username\":\"%s\",\"default_password\":%s,\"administrator\":%s}\n",
                   result->user, result->default_password ? "true" : "false",
                   result->administrator ? "true" : "false");
        else
            puts("\r\n{\"authenticated\":false}");
        return EXIT_SUCCESS;
    }
    switch (result->result) {
    case WEB_DENIED: return error_reply("401 Unauthorized", "{\"error\":\"denied\"}");
    case WEB_LIMIT: return error_reply("429 Too Many Requests", "{\"error\":\"rate_limited\"}");
    case WEB_INVALID: return error_reply("400 Bad Request", "{\"error\":\"invalid\"}");
    case WEB_CONFLICT: return error_reply("409 Conflict", "{\"error\":\"conflict\"}");
    default: return error_reply("503 Service Unavailable", "{\"error\":\"unavailable\"}");
    }
}

static int native_telemetry(void)
{
    const char *query = variable("QUERY_STRING");
    if (strcmp(variable("REQUEST_METHOD"), "GET") || (*query && strcmp(query, "workload=1")))
        return error_reply("400 Bad Request", "{\"error\":\"invalid\"}");
    const unsigned char request[] = {ADMIN_VERSION, ADMIN_CAPABILITIES};
    unsigned char response;
    if (observer_exchange(request, sizeof(request), &response, sizeof(response), 5, true) != 1 ||
        response != ADMIN_OK)
        return error_reply("401 Unauthorized", "{\"error\":\"denied\"}");
    execl(WEB_TELEMETRY, WEB_TELEMETRY, NULL);
    return error_reply("503 Service Unavailable", "{\"error\":\"unavailable\"}");
}

static int listener_api(void)
{
    const char *method = variable("REQUEST_METHOD"), *query = variable("QUERY_STRING");
    unsigned char action = 0;
    if (!strcmp(method, "GET") && !*query)
        action = WEB_LISTENER_STATUS;
    else if (!strcmp(method, "POST") && admin_json_origin()) {
        if (!strcmp(query, "action=trial")) action = WEB_LISTENER_TRIAL;
        else if (!strcmp(query, "action=confirm")) action = WEB_LISTENER_CONFIRM;
        else if (!strcmp(query, "action=cancel")) action = WEB_LISTENER_CANCEL;
    }
    if (!action)
        return error_reply("403 Forbidden", "{\"error\":\"origin\"}");
    enum { BASE = WEB_HEADER + WEB_LISTENER_CONTEXT };
    unsigned char request[BASE + CONFIG_MAX_BODY] = {WEB_VERSION, action};
    if (!native_token(request + 2))
        return error_reply("401 Unauthorized", "{\"error\":\"session\"}");
    size_t length = action == WEB_LISTENER_STATUS ? 0 : read_body(request + BASE);
    if (action != WEB_LISTENER_STATUS && (!length || length > WEB_MAX_BODY))
        return error_reply("400 Bad Request", "{\"error\":\"invalid\"}");
    if (action == WEB_LISTENER_CONFIRM) {
        struct in_addr ip;
        const char *port = variable("SERVER_PORT");
        size_t digits = strspn(port, "0123456789");
        if (!digits || digits >= WEB_LISTENER_PORT || port[digits] ||
            inet_pton(AF_INET, variable("SERVER_ADDR"), &ip) != 1 ||
            !inet_ntop(AF_INET, &ip, (char *)request + WEB_HEADER, WEB_LISTENER_ADDRESS))
            return error_reply("503 Service Unavailable", "{\"error\":\"endpoint\"}");
        memcpy(request + WEB_HEADER + WEB_LISTENER_ADDRESS, port, digits);
    }
    unsigned char response[WEB_MAX_BODY + 1] = {0};
    ssize_t received = observer_exchange(request, BASE + length, response, sizeof(response), 15, false);
    explicit_bzero(request, sizeof(request));
    if (received == 1 && response[0] == WEB_DENIED)
        return error_reply("401 Unauthorized", "{\"error\":\"session\"}");
    if (received > 1 && received <= (ssize_t)sizeof(response)) {
        const char *code = response[0] == WEB_OK ? "200 OK" :
                           response[0] == WEB_CONFLICT ? "409 Conflict" :
                           response[0] == WEB_INVALID ? "400 Bad Request" : "503 Service Unavailable";
        return reply(code, response + 1, (size_t)received - 1);
    }
    return error_reply("503 Service Unavailable", "{\"error\":\"unavailable\"}");
}

int main(void)
{
    if (!native_web())
        return error_reply("404 Not Found", "{\"error\":\"unavailable\"}");
    const char *path = variable("SCRIPT_NAME");
    if (!strcmp(path, "/api/telemetry"))
        return native_telemetry();
    if (!strcmp(path, "/api/listener"))
        return listener_api();
    if (strcmp(path, "/api/session"))
        return error_reply("404 Not Found", "{\"error\":\"unavailable\"}");
    unsigned char action = session_action();
    if (!action)
        return error_reply("403 Forbidden", "{\"error\":\"origin\"}");
    unsigned char request[WEB_HEADER + CONFIG_MAX_BODY] = {WEB_VERSION, action};
    struct web_reply response = {0};
    size_t size = action == WEB_STATUS ? 0 : read_body(request + WEB_HEADER);
    if (action != WEB_STATUS && (!size || size > WEB_MAX_BODY)) {
        explicit_bzero(request, sizeof(request));
        return error_reply("400 Bad Request", "{\"error\":\"invalid\"}");
    }
    if (action != WEB_LOGIN && !native_token(request + 2))
        memset(request + 2, 0, WEB_TOKEN_SIZE);
    int timeout = action == WEB_PASSWORD ? 132 : 15;
    ssize_t count = observer_exchange(request, WEB_HEADER + size, &response, sizeof(response), timeout, false);
    explicit_bzero(request, sizeof(request));
    int result = count == sizeof(response) ? session_reply(action, &response) :
        error_reply("503 Service Unavailable", "{\"error\":\"unavailable\"}");
    explicit_bzero(&response, sizeof(response));
    return result;
}
