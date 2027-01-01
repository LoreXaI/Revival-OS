#define _GNU_SOURCE
#include "admin-json-cgi.h"
#include "management-protocol.h"

#include <arpa/inet.h>
#include <sys/mman.h>

#define MEDIA_CATALOG_AFTER "action=catalog&after="

static unsigned char management_action(const char *path, const char *query, bool post)
{
    static const struct {
        const char *path;
        const char *query;
        unsigned char operation;
    } routes[] = {
        {"/api/network", "", MANAGEMENT_NETWORK_STATUS},
        {"/api/network", "action=trial", MANAGEMENT_NETWORK_TRIAL},
        {"/api/network", "action=confirm", MANAGEMENT_NETWORK_CONFIRM},
        {"/api/network", "action=cancel", MANAGEMENT_NETWORK_CANCEL},
        {"/api/access", "", MANAGEMENT_ACCESS_GET},
        {"/api/access", "action=create", MANAGEMENT_ACCESS_CREATE},
        {"/api/access", "action=permission", MANAGEMENT_ACCESS_PERMISSION},
        {"/api/access", "action=password", MANAGEMENT_ACCESS_PASSWORD},
        {"/api/access", "action=revoke", MANAGEMENT_ACCESS_REVOKE},
        {"/api/access", "action=setup", MANAGEMENT_ACCESS_SETUP},
        {"/api/share-permissions", "", MANAGEMENT_SHARE_PERMISSIONS_GET},
        {"/api/share-permissions", "action=save", MANAGEMENT_SHARE_PERMISSIONS_SAVE},
        {"/api/logs", "", MANAGEMENT_LOGS},
        {"/api/logs", "action=clear-view", MANAGEMENT_LOGS_CLEAR_VIEW},
        {"/api/power", "", MANAGEMENT_POWER_STATUS},
        {"/api/power", "action=prepare", MANAGEMENT_POWER_PREPARE},
        {"/api/power", "action=reboot", MANAGEMENT_POWER_REBOOT},
        {"/api/power", "action=poweroff", MANAGEMENT_POWER_POWEROFF},
        {"/api/remote", "", MANAGEMENT_REMOTE_STATUS},
        {"/api/remote", "action=trial", MANAGEMENT_REMOTE_TRIAL},
        {"/api/remote", "action=confirm", MANAGEMENT_REMOTE_CONFIRM},
        {"/api/remote", "action=cancel", MANAGEMENT_REMOTE_CANCEL},
        {"/api/remote", "action=telnet-password", MANAGEMENT_REMOTE_TELNET_PASSWORD},
        {"/api/sftp-data", "", MANAGEMENT_SFTP_DATA_GET},
        {"/api/sftp-data", "action=save", MANAGEMENT_SFTP_DATA_SAVE},
        {"/api/storage-layout", "action=smart-db", MANAGEMENT_SMART_DB},
        {"/api/storage-layout", "action=smart-update", MANAGEMENT_SMART_UPDATE},
        {"/api/storage-layout", "action=smart-rollback", MANAGEMENT_SMART_ROLLBACK},
        {"/api/storage-layout", "action=smart-short-pause", MANAGEMENT_SMART_SHORT_PAUSE},
        {"/api/storage-layout", "action=smart-long-pause", MANAGEMENT_SMART_LONG_PAUSE},
        {"/api/storage-layout", "action=smart-short-resume", MANAGEMENT_SMART_SHORT_RESUME},
        {"/api/storage-layout", "action=smart-long-resume", MANAGEMENT_SMART_LONG_RESUME},
        {"/api/storage-layout", "", MANAGEMENT_STORAGE_STATUS},
        {"/api/storage-layout", "action=inspect", MANAGEMENT_STORAGE_INSPECT},
        {"/api/storage-layout", "action=identify", MANAGEMENT_STORAGE_IDENTIFY},
        {"/api/storage-layout", "action=plan", MANAGEMENT_STORAGE_PLAN},
        {"/api/storage-layout", "action=commit", MANAGEMENT_STORAGE_COMMIT},
        {"/api/storage-alert", "", MANAGEMENT_STORAGE_ALERT_ACK},
        {"/api/storage-events", "action=clear-history", MANAGEMENT_STORAGE_CLEAR_HISTORY},
        {"/api/apps", "", MANAGEMENT_APP_LIST},
        {"/api/apps", "action=inspect", MANAGEMENT_APP_INSPECT},
        {"/api/apps", "action=install", MANAGEMENT_APP_INSTALL},
        {"/api/apps", "action=rollback", MANAGEMENT_APP_ROLLBACK},
        {"/api/apps", "action=uninstall", MANAGEMENT_APP_UNINSTALL},
        {"/api/system-update", "", MANAGEMENT_UPDATE_STATUS},
        {"/api/system-update", "action=begin", MANAGEMENT_UPDATE_BEGIN},
        {"/api/system-update", "action=chunk", MANAGEMENT_UPDATE_CHUNK},
        {"/api/system-update", "action=verify", MANAGEMENT_UPDATE_VERIFY},
        {"/api/system-update", "action=arm", MANAGEMENT_UPDATE_ARM},
        {"/api/system-update", "action=cancel", MANAGEMENT_UPDATE_CANCEL},
        {"/api/amule", "action=status", MANAGEMENT_AMULE_STATUS},
        {"/api/amule", "action=summary", MANAGEMENT_AMULE_SUMMARY},
        {"/api/amule", "action=ports", MANAGEMENT_AMULE_PORTS},
        {"/api/amule", "action=start", MANAGEMENT_AMULE_START},
        {"/api/amule", "action=stop", MANAGEMENT_AMULE_STOP},
        {"/api/amule", "action=restart", MANAGEMENT_AMULE_RESTART},
        {"/api/media", "action=status", MANAGEMENT_MEDIA_STATUS},
        {"/api/media", "action=start", MANAGEMENT_MEDIA_START},
        {"/api/media", "action=stop", MANAGEMENT_MEDIA_STOP},
        {"/api/media", "action=restart", MANAGEMENT_MEDIA_RESTART},
        {"/api/media", "action=index", MANAGEMENT_MEDIA_INDEX},
        {"/api/media", "action=log", MANAGEMENT_MEDIA_LOG},
        {"/api/media", "action=catalog", MANAGEMENT_MEDIA_CATALOG},
        {"/api/accounts", "", MANAGEMENT_ACCOUNTS_GET},
        {"/api/accounts", "action=account-create", MANAGEMENT_ACCOUNT_CREATE},
        {"/api/accounts", "action=account-password", MANAGEMENT_ACCOUNT_PASSWORD},
        {"/api/accounts", "action=account-lock", MANAGEMENT_ACCOUNT_LOCK},
        {"/api/accounts", "action=account-remove", MANAGEMENT_ACCOUNT_REMOVE},
        {"/api/accounts", "action=group-create", MANAGEMENT_GROUP_CREATE},
        {"/api/accounts", "action=group-members", MANAGEMENT_GROUP_MEMBERS},
        {"/api/accounts", "action=group-remove", MANAGEMENT_GROUP_REMOVE},
        {"/api/torrents", "", MANAGEMENT_TORRENT_LIST},
        {"/api/torrents", "action=crypto-status", MANAGEMENT_TORRENT_CRYPTO_STATUS},
        {"/api/torrents", "action=network-status", MANAGEMENT_TORRENT_NETWORK_STATUS},
        {"/api/torrents", "action=add", MANAGEMENT_TORRENT_ADD},
        {"/api/torrents", "action=add-file", MANAGEMENT_TORRENT_UPLOAD_FILE},
        {"/api/torrents", "action=inspect-file", MANAGEMENT_TORRENT_INSPECT_FILE},
        {"/api/torrents", "action=prepare-magnet", MANAGEMENT_TORRENT_PREPARE_MAGNET},
        {"/api/torrents", "action=inspect-magnet", MANAGEMENT_TORRENT_INSPECT_MAGNET},
        {"/api/torrents", "action=apply-magnet", MANAGEMENT_TORRENT_APPLY_MAGNET},
        {"/api/torrents", "action=pause", MANAGEMENT_TORRENT_PAUSE},
        {"/api/torrents", "action=resume", MANAGEMENT_TORRENT_RESUME},
        {"/api/torrents", "action=remove", MANAGEMENT_TORRENT_REMOVE},
        {"/api/torrents", "action=recheck", MANAGEMENT_TORRENT_RECHECK},
        {"/api/torrents", "action=peers", MANAGEMENT_TORRENT_PEERS},
        {"/api/torrents", "action=queue", MANAGEMENT_TORRENT_QUEUE},
        {"/api/torrents", "action=files", MANAGEMENT_TORRENT_FILES},
        {"/api/torrents", "action=trackers", MANAGEMENT_TORRENT_TRACKERS},
        {"/api/torrents", "action=pieces", MANAGEMENT_TORRENT_PIECES},
        {"/api/torrents", "action=file-priority", MANAGEMENT_TORRENT_FILE_PRIORITY},
        {"/api/torrents", "action=announce", MANAGEMENT_TORRENT_ANNOUNCE},
        {"/api/torrents", "action=stop", MANAGEMENT_TORRENT_STOP},
        {"/api/tls", "", MANAGEMENT_TLS_STATUS},
        {"/api/tls", "action=renew", MANAGEMENT_TLS_RENEW},
        {"/api/tls", "action=import", MANAGEMENT_TLS_IMPORT},
        {"/api/tls", "action=restore", MANAGEMENT_TLS_RESTORE},
        {"/api/tls", "action=confirm", MANAGEMENT_TLS_CONFIRM},
        {"/api/tls", "action=cancel", MANAGEMENT_TLS_CANCEL},
    };
    if (!post && !strcmp(path, "/api/torrents") && !strncmp(query, "offset=", 7) &&
        management_torrent_offset(query + 7))
        return MANAGEMENT_TORRENT_LIST;
    if (!post && !strcmp(path, "/api/media") &&
        !strncmp(query, MEDIA_CATALOG_AFTER, sizeof(MEDIA_CATALOG_AFTER) - 1) &&
        management_media_cursor(query + sizeof(MEDIA_CATALOG_AFTER) - 1))
        return MANAGEMENT_MEDIA_CATALOG;
    for (size_t index = 0; index < sizeof(routes) / sizeof(*routes); index++)
        if (post != management_read(routes[index].operation) &&
            !strcmp(path, routes[index].path) && !strcmp(query, routes[index].query))
            return routes[index].operation;
    return 0;
}

static bool management_address(unsigned char *destination)
{
    struct in_addr ip;
    return inet_pton(AF_INET, variable("SERVER_ADDR"), &ip) == 1 &&
           inet_ntop(AF_INET, &ip, (char *)destination, MANAGEMENT_IPV4_SIZE);
}

static bool native_network_endpoint(unsigned char *destination)
{
    struct in_addr address;
    const char *text = variable("SERVER_PORT");
    unsigned port = 0;
    size_t size = strlen(text);
    if (!size || size > 5 || strspn(text, "0123456789") != size ||
        inet_pton(AF_INET, variable("SERVER_ADDR"), &address) != 1)
        return false;
    for (size_t i = 0; i < size; i++) port = port * 10 + (unsigned)(text[i] - '0');
    if (port < 1024 || port > 65535)
        return false;
    memcpy(destination, &address.s_addr, sizeof(address.s_addr));
    destination[4] = (unsigned char)(port >> 8);
    destination[5] = (unsigned char)port;
    return true;
}

static int read_upload(size_t remaining)
{
    if (!remaining)
        return -1;
    int file = memfd_create("revival-web-upload", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (file < 0)
        return -1;
    unsigned char buffer[4096];
    while (remaining) {
        size_t count = remaining < sizeof(buffer) ? remaining : sizeof(buffer);
        if (fread(buffer, 1, count, stdin) != count ||
            write(file, buffer, count) != (ssize_t)count)
            break;
        remaining -= count;
    }
    explicit_bzero(buffer, sizeof(buffer));
    if (!remaining && fcntl(file, F_ADD_SEALS, MANAGEMENT_UPLOAD_SEALS) == 0 &&
        lseek(file, 0, SEEK_SET) == 0)
        return file;
    close(file);
    return -1;
}

int main(void)
{
    if (!browser_authorized())
        return error_reply("403 Forbidden", "{\"error\":\"denied\",\"message\":\"Accesso negato.\"}");

    const char *method = variable("REQUEST_METHOD");
    bool post = !strcmp(method, "POST");
    if (!post && strcmp(method, "GET"))
        return error_reply("405 Method Not Allowed", "{\"error\":\"method\",\"message\":\"Metodo non ammesso.\"}");
    const char *query = variable("QUERY_STRING");
    unsigned char action = management_action(variable("SCRIPT_NAME"), query, post);
    unsigned int maximum = management_body_limit(action);
    unsigned char request[MANAGEMENT_HEADER_SIZE + maximum];
    memset(request, 0, MANAGEMENT_HEADER_SIZE);
    request[0] = MANAGEMENT_VERSION;
    request[1] = action;
    if (native_web() && management_network(request[1]))
        request[1] += MANAGEMENT_NATIVE_NETWORK_STATUS - MANAGEMENT_NETWORK_STATUS;
    const size_t upload = management_upload_limit(request[1]);
    if ((management_tls(request[1]) || management_apps(request[1]) ||
         management_update(request[1]) || management_amule(request[1]) ||
         management_media(request[1]) || management_sftp_data(request[1]) ||
         request[1] == MANAGEMENT_STORAGE_ALERT_ACK ||
         request[1] == MANAGEMENT_STORAGE_IDENTIFY || management_smart(request[1])) && !native_web())
        return error_reply("403 Forbidden", "{\"error\":\"native_listener_required\"}");
    if (post && !admin_content_origin(upload ? "application/octet-stream" : "application/json"))
        return error_reply("403 Forbidden", "{\"error\":\"origin\",\"message\":\"Origine della richiesta non ammessa.\"}");
    size_t body = request[1] && post && !upload ? read_body_limit(request + MANAGEMENT_HEADER_SIZE, maximum) : 0;
    if (request[1] == MANAGEMENT_UPDATE_CHUNK) {
        const char *position = variable("HTTP_X_REVIVAL_UPDATE");
        body = strnlen(position, MANAGEMENT_SYSTEM_CHUNK_HEADER + 1);
        if (body < 34 || body > MANAGEMENT_SYSTEM_CHUNK_HEADER)
            return error_reply("400 Bad Request", "{\"error\":\"invalid_chunk\"}");
        memcpy(request + MANAGEMENT_HEADER_SIZE, position, body);
    }
    if (management_torrent_file(request[1])) {
        const char *options = variable("HTTP_X_REVIVAL_TORRENT_OPTIONS");
        body = strnlen(options, MANAGEMENT_TORRENT_OPTIONS + 1);
        if (body > MANAGEMENT_TORRENT_OPTIONS)
            return error_reply("400 Bad Request", "{\"error\":\"invalid_request\"}");
        memcpy(request + MANAGEMENT_HEADER_SIZE, options, body);
    }
    if (!request[1] || (post && !body && !upload))
        return error_reply("400 Bad Request", "{\"error\":\"request\",\"message\":\"Richiesta non valida.\"}");

    if ((management_network(request[1]) && !management_address(request + 2)) ||
        (management_native_network(request[1]) && !native_network_endpoint(request + 2)))
        return error_reply("503 Service Unavailable", "{\"error\":\"address\",\"message\":\"Indirizzo locale non disponibile.\"}");
    if (request[1] == MANAGEMENT_TORRENT_LIST && *query)
        memcpy(request + 2, query + 7, strlen(query + 7) + 1);
    if (request[1] == MANAGEMENT_MEDIA_CATALOG && strcmp(query, "action=catalog")) {
        const char *cursor = query + sizeof(MEDIA_CATALOG_AFTER) - 1;
        memcpy(request + 2, cursor, strlen(cursor) + 1);
    }
    size_t upload_length = body_length(upload + 1024);
    if (upload && upload_length > upload)
        return error_reply("413 Content Too Large", "{\"error\":\"upload_too_large\",\"message\":\"File oltre il limite di caricamento.\"}");
    int file = upload ? read_upload(upload_length) : -1;
    if (upload && file < 0)
        return error_reply("400 Bad Request", "{\"error\":\"upload\",\"message\":\"File assente, incompleto o troppo grande.\"}");

    size_t limit = management_reply_limit(request[1]);
    unsigned char response[1 + limit];
    ssize_t length = observer_exchange_fd(request, MANAGEMENT_HEADER_SIZE + body,
                                         response, 1 + limit, 132, native_web(), file);
    if (file >= 0)
        close(file);
    bool queued = management_queued(request[1]);
    explicit_bzero(request, sizeof(request));
    if (queued && length > 1 && length <= CONFIG_MAX_REPLY + 1 &&
        response[0] == CONFIG_OK && !memchr(response + 1, 0, (size_t)length - 1))
        return reply("202 Accepted", response + 1, (size_t)length - 1);
    return json_response(response, length, limit);
}
