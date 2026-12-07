#define _GNU_SOURCE
#include "admin-json-cgi.h"

#include <jansson.h>

static int digit(unsigned char value)
{
    if (value >= '0' && value <= '9') return value - '0';
    if (value >= 'a' && value <= 'f') return value - 'a' + 10;
    if (value >= 'A' && value <= 'F') return value - 'A' + 10;
    return -1;
}

static bool decode(char *value)
{
    char *source = value, *target = value;
    while (*source) {
        unsigned char byte = (unsigned char)*source++;
        if (byte == '%') {
            if (!source[0] || !source[1]) return false;
            int high = digit((unsigned char)source[0]), low = digit((unsigned char)source[1]);
            if (high < 0 || low < 0) return false;
            byte = (unsigned char)(high * 16 + low);
            source += 2;
        } else if (byte == '+') {
            byte = ' ';
        }
        if (byte < ' ' || byte == 127) return false;
        *target++ = (char)byte;
    }
    *target = 0;
    return true;
}

static size_t listing(const char *query, unsigned char *body)
{
    char params[3 * CONFIG_MAX_BODY + 1];
    if (strlen(query) >= sizeof(params)) return 0;
    strcpy(params, query);
    json_auto_t *value = json_object();
    if (!value) return 0;
    for (char *part = params; part && *part;) {
        char *next = strchr(part, '&');
        if (next) *next++ = 0;
        char *text = strchr(part, '=');
        if (!text) return 0;
        *text++ = 0;
        if (json_object_get(value, part) || !decode(text)) return 0;
        json_t *item;
        if (!strcmp(part, "offset")) {
            if (!*text || strlen(text) > 5 || strspn(text, "0123456789") != strlen(text)) return 0;
            item = json_integer(strtol(text, NULL, 10));
        } else if (!strcmp(part, "share") || !strcmp(part, "path")) {
            item = json_string(text);
        } else {
            return 0;
        }
        if (!item || json_object_set_new(value, part, item)) return 0;
        part = next;
    }
    size_t size = json_dumpb(value, (char *)body, CONFIG_MAX_BODY, JSON_COMPACT);
    return size <= CONFIG_MAX_BODY ? size : 0;
}

int main(void)
{
    if (!native_web() || strcmp(variable("SCRIPT_NAME"), "/api/files"))
        return error_reply("404 Not Found", "{\"error\":\"unavailable\"}");
    const char *method = variable("REQUEST_METHOD");
    const char *query = variable("QUERY_STRING");
    unsigned char request[WEB_HEADER + CONFIG_MAX_BODY] = {WEB_VERSION};
    if (!native_token(request + 2))
        return error_reply("401 Unauthorized", "{\"error\":\"session\"}");
    size_t size = 0;
    if (!strcmp(method, "GET")) {
        request[1] = WEB_FILES_LIST;
        size = listing(query, request + WEB_HEADER);
    } else if (!strcmp(method, "POST") && admin_json_origin()) {
        if (!strcmp(query, "action=rename")) request[1] = WEB_FILES_RENAME;
        if (!strcmp(query, "action=move")) request[1] = WEB_FILES_MOVE;
        if (!strcmp(query, "action=delete")) request[1] = WEB_FILES_DELETE;
        if (!strcmp(query, "action=mkdir")) request[1] = WEB_FILES_MKDIR;
        size = read_body(request + WEB_HEADER);
    } else {
        return error_reply("403 Forbidden", "{\"error\":\"origin\"}");
    }
    if (!size || !request[1])
        return error_reply("400 Bad Request", "{\"error\":\"invalid\"}");
    unsigned char response[WEB_FILES_REPLY + 1];
    ssize_t length = observer_exchange(request, WEB_HEADER + size, response, sizeof(response), 35, false);
    return json_response(response, length, WEB_FILES_REPLY);
}
