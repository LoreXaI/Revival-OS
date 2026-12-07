#define _GNU_SOURCE
#include "admin-json-cgi.h"

#define CONFIG_HEADER_SIZE (2 + CONFIG_DOMAIN_SIZE)

static unsigned char parse_action(const char *value, size_t size)
{
    static const struct {
        const char *name;
        unsigned char operation;
    } actions[] = {
        {"validate", CONFIG_VALIDATE}, {"save", CONFIG_SAVE},
        {"apply", CONFIG_APPLY}, {"rollback", CONFIG_ROLLBACK},
    };
    for (size_t i = 0; i < sizeof(actions) / sizeof(*actions); i++) {
        if (strlen(actions[i].name) == size && !memcmp(value, actions[i].name, size))
            return actions[i].operation;
    }
    return 0;
}

static bool parse_domain(const char *value, size_t size, unsigned char *domain)
{
    if (!size || size >= CONFIG_DOMAIN_SIZE || value[0] < 'a' || value[0] > 'z')
        return false;
    for (size_t i = 1; i < size; i++) {
        unsigned char byte = (unsigned char)value[i];
        if ((byte < 'a' || byte > 'z') && (byte < '0' || byte > '9') && byte != '-')
            return false;
    }
    memcpy(domain, value, size);
    return true;
}

static unsigned char parse_query(const char *query, bool post, unsigned char *domain)
{
    if (!*query)
        return post ? 0 : CONFIG_CATALOG;

    unsigned char operation = 0;
    for (;;) {
        size_t size = strcspn(query, "&");
        if (size >= 7 && !memcmp(query, "domain=", 7) && !domain[0]) {
            if (!parse_domain(query + 7, size - 7, domain))
                return 0;
        } else if (size >= 7 && post && !operation && !memcmp(query, "action=", 7)) {
            operation = parse_action(query + 7, size - 7);
            if (!operation)
                return 0;
        } else {
            return 0;
        }
        if (!query[size])
            break;
        query += size + 1;
    }
    return domain[0] ? (post ? operation : CONFIG_GET) : 0;
}

static ssize_t invoke(const unsigned char *request, size_t size, unsigned char *response)
{
    bool lifecycle = request[1] == CONFIG_APPLY || request[1] == CONFIG_ROLLBACK;
    return exchange(request, size, response, lifecycle ? 265 : 65);
}

int main(void)
{
    if (!browser_authorized())
        return error_reply("403 Forbidden", "{\"error\":\"denied\",\"message\":\"Accesso negato.\"}");

    const char *method = variable("REQUEST_METHOD");
    bool post = !strcmp(method, "POST");
    if (!post && strcmp(method, "GET"))
        return error_reply("405 Method Not Allowed", "{\"error\":\"method\",\"message\":\"Metodo non ammesso.\"}");
    if (post && !admin_json_origin())
        return error_reply("403 Forbidden", "{\"error\":\"origin\",\"message\":\"Origine della richiesta non ammessa.\"}");

    unsigned char request[CONFIG_HEADER_SIZE + CONFIG_MAX_BODY] = {CONFIG_RPC_VERSION};
    request[1] = parse_query(variable("QUERY_STRING"), post, request + 2);
    size_t body_size = request[1] && post ? read_body(request + CONFIG_HEADER_SIZE) : 0;
    if (!request[1] || (post && !body_size))
        return error_reply("400 Bad Request", "{\"error\":\"request\",\"message\":\"Richiesta non valida.\"}");

    unsigned char response[1 + CONFIG_MAX_REPLY];
    ssize_t length = invoke(request, CONFIG_HEADER_SIZE + body_size, response);
    return json_response(response, length, CONFIG_MAX_REPLY);
}
