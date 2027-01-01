#define _GNU_SOURCE
#include "admin-protocol.h"
#include "management-protocol.h"
#ifdef REVIVAL_NATIVE_WEB
#include "web-session.h"
#include <jansson.h>
#include <sys/prctl.h>
#endif

#include <arpa/inet.h>

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/time.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <syslog.h>
#include <unistd.h>

struct command {
    const char *path;
    const char *argument;
    const char *writable_path;
};

static const struct command commands[] = {
    [ADMIN_SMB_STATUS] = {"/usr/sbin/revival-smb-read-only", "status", "/usr/sbin/revival-smb-read-write"},
    [ADMIN_SMB_START] = {"/usr/sbin/revival-smb-read-only", "start", "/usr/sbin/revival-smb-read-write"},
    [ADMIN_SMB_STOP] = {"/usr/sbin/revival-smb-read-only", "stop", NULL},
    [ADMIN_NFS_STATUS] = {"/usr/sbin/revival-nfs-read-only", "status", "/usr/sbin/revival-nfs-read-write"},
    [ADMIN_NFS_START] = {"/usr/sbin/revival-nfs-read-only", "start", "/usr/sbin/revival-nfs-read-write"},
    [ADMIN_NFS_STOP] = {"/usr/sbin/revival-nfs-read-only", "stop", NULL},
    [ADMIN_RTORRENT_STATUS] = {"/etc/init.d/S53revival-rtorrent", "status"},
    [ADMIN_RTORRENT_START] = {"/etc/init.d/S53revival-rtorrent", "start"},
    [ADMIN_RTORRENT_STOP] = {"/etc/init.d/S53revival-rtorrent", "stop"},
    [ADMIN_LOG_SNAPSHOT] = {"/usr/sbin/revival-log-snapshot", "--persist"},
};

static volatile sig_atomic_t stopping;

static void request_stop(int signal_number)
{
    (void)signal_number;
    stopping = 1;
}

static uintmax_t number(const char *value)
{
    char *end;
    errno = 0;
    uintmax_t result = strtoumax(value, &end, 10);
    if (value[0] < '0' || value[0] > '9' || *end || errno || result == 0)
        exit(EXIT_FAILURE);
    return result;
}

static unsigned char run_operation(unsigned char operation)
{
    if (operation == ADMIN_CAPABILITIES)
        return ADMIN_OK;
    const struct command *command = &commands[operation];
    const char *path = command->path;
    struct statvfs storage;
    if (command->writable_path && statvfs("/srv/revival/data", &storage) == 0 &&
        !(storage.f_flag & ST_RDONLY))
        path = command->writable_path;
    pid_t child = fork();
    if (child < 0)
        return ADMIN_FAILED;
    if (child == 0) {
        int null = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (null < 0 || dup2(null, STDIN_FILENO) < 0 || dup2(null, STDOUT_FILENO) < 0)
            _exit(126);
        char *const argv[] = {"busybox", "timeout", "-k", "3", "25",
                             (char *)path, (char *)command->argument, NULL};
        char *const environment[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL};
        execve("/bin/busybox", argv, environment);
        _exit(127);
    }

    int status;
    pid_t waited;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    if (waited != child || !WIFEXITED(status))
        return ADMIN_FAILED;
    if (WEXITSTATUS(status) == 0 && operation == ADMIN_RTORRENT_START)
        return run_operation(ADMIN_RTORRENT_STATUS) == ADMIN_OK ? ADMIN_OK : ADMIN_FAILED;
    if (WEXITSTATUS(status) == 0)
        return ADMIN_OK;
    if (WEXITSTATUS(status) == 1 && !strcmp(command->argument, "status"))
        return ADMIN_NOT_READY;
    return ADMIN_FAILED;
}

static void config_error(int client, unsigned char status)
{
    static const char message[] = "{\"error\":\"broker\",\"message\":\"Richiesta di configurazione non disponibile.\"}";
    struct iovec parts[] = {{&status, 1}, {(void *)message, sizeof(message) - 1}};
    struct msghdr reply = {.msg_iov = parts, .msg_iovlen = 2};
    (void)sendmsg(client, &reply, MSG_DONTWAIT | MSG_NOSIGNAL);
}

enum json_tool { TOOL_CONFIG, TOOL_MANAGEMENT, TOOL_TORRENTS, TOOL_APPS, TOOL_FILES };

static int json_input(const unsigned char *body, size_t body_length, int upload)
{
    if (upload >= 0) {
        char path[48];
        snprintf(path, sizeof(path), "/proc/self/fd/%d", upload);
        /* Obtain an independent file position on the broker-validated, sealed input. */
        return open(path, O_RDONLY | O_CLOEXEC);
    }
    int input = memfd_create("revival-admin-request", MFD_CLOEXEC);
    if (input >= 0 && (write(input, body, body_length) != (ssize_t)body_length ||
        lseek(input, 0, SEEK_SET) < 0)) {
        close(input);
        return -1;
    }
    return input;
}

static void run_json_tool(int client, const char *program, char *const args[],
                          const unsigned char *body, size_t body_length, enum json_tool tool,
                          size_t response_limit, int upload)
{
    unsigned char response[response_limit + 3];
    int input = json_input(body, body_length, upload);
    int output = memfd_create("revival-admin-response", MFD_CLOEXEC);
    if (input < 0 || output < 0)
        goto unavailable;
    pid_t child = fork();
    if (child < 0)
        goto unavailable;
    if (child == 0) {
        if (dup2(input, STDIN_FILENO) < 0 || dup2(output, STDOUT_FILENO) < 0)
            _exit(126);
        if (tool != TOOL_CONFIG) {
            int null = open("/dev/null", O_WRONLY | O_CLOEXEC);
            if (null < 0 || dup2(null, STDERR_FILENO) < 0)
                _exit(126);
        }
        char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL};
        execve(program, args, env);
        _exit(127);
    }

    int status;
    pid_t waited;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    if (waited != child || !WIFEXITED(status) || lseek(output, 0, SEEK_SET) < 0)
        goto unavailable;
    unsigned char result = WEXITSTATUS(status);
    if (tool == TOOL_APPS) {
        switch (result) {
        case 0: result = CONFIG_OK; break;
        case 2: result = CONFIG_INVALID; break;
        case 3: result = CONFIG_CONFLICT; break;
        case 4: result = CONFIG_UNAVAILABLE; break;
        default: goto unavailable;
        }
    } else if (tool == TOOL_TORRENTS) {
        switch (result) {
        case 0: result = CONFIG_OK; break;
        case 2: result = CONFIG_INVALID; break;
        case 3: result = CONFIG_UNAVAILABLE; break;
        case 4: result = CONFIG_CONFLICT; break;
        default: goto unavailable;
        }
    } else if (tool == TOOL_MANAGEMENT) {
        if (result == 0)
            result = CONFIG_OK;
        else if (result == CONFIG_OK)
            goto unavailable;
    }
    ssize_t count = read(output, response + 1, response_limit + 2);
    if (result < CONFIG_OK || result > CONFIG_FORBIDDEN || count < 2 ||
        count > (ssize_t)response_limit + 1 || response[count] != '\n' ||
        memchr(response + 1, 0, (size_t)count))
        goto unavailable;
    response[0] = result;
    syslog(LOG_NOTICE, "administration=%s action=%s result=%u",
           tool != TOOL_CONFIG ? args[5] : "configuration", tool != TOOL_CONFIG ? args[6] : args[2], result);
    (void)send(client, response, (size_t)count, MSG_DONTWAIT | MSG_NOSIGNAL);
    close(input);
    close(output);
    return;

unavailable:
    if (input >= 0)
        close(input);
    if (output >= 0)
        close(output);
    config_error(client, CONFIG_UNAVAILABLE);
}

static void handle_config(int client, unsigned char *request, size_t length)
{
    enum { HEADER = 2 + CONFIG_DOMAIN_SIZE };
    static const char *operations[] = {
        [CONFIG_CATALOG] = "catalog", [CONFIG_GET] = "get",
        [CONFIG_VALIDATE] = "validate", [CONFIG_SAVE] = "save",
        [CONFIG_APPLY] = "apply", [CONFIG_ROLLBACK] = "rollback",
    };
    if (length < HEADER || length > HEADER + CONFIG_MAX_BODY ||
        request[1] < CONFIG_CATALOG || request[1] >= CONFIG_OPERATION_COUNT) {
        config_error(client, CONFIG_INVALID);
        return;
    }
    const unsigned char operation = request[1];
    char *domain = (char *)request + 2;
    size_t domain_length = strnlen(domain, CONFIG_DOMAIN_SIZE);
    size_t body_length = length - HEADER;
    if (domain_length >= CONFIG_DOMAIN_SIZE ||
        (operation == CONFIG_CATALOG ? domain_length != 0 :
         domain[0] < 'a' || domain[0] > 'z' ||
         strspn(domain, "abcdefghijklmnopqrstuvwxyz0123456789-") != domain_length) ||
        (operation <= CONFIG_GET ? body_length != 0 : body_length == 0) ||
        memchr(request + HEADER, 0, body_length)) {
        config_error(client, CONFIG_INVALID);
        return;
    }
    for (size_t index = domain_length; index < CONFIG_DOMAIN_SIZE; index++) {
        if (domain[index]) {
            config_error(client, CONFIG_INVALID);
            return;
        }
    }

    char *const args[] = {"revivalctl", "--rpc", (char *)operations[operation],
                          operation == CONFIG_CATALOG ? NULL : domain, NULL};
    run_json_tool(client, "/usr/sbin/revivalctl", args, request + HEADER, body_length,
                  TOOL_CONFIG, CONFIG_MAX_REPLY, -1);
}

static bool valid_upload(int file, unsigned limit)
{
    struct stat object;
    if (file < 0)
        return false;
    int seals = fcntl(file, F_GET_SEALS);
    return seals >= 0 && (seals & MANAGEMENT_UPLOAD_SEALS) == MANAGEMENT_UPLOAD_SEALS &&
           fstat(file, &object) == 0 && S_ISREG(object.st_mode) &&
           object.st_size > 0 && (uintmax_t)object.st_size <= limit;
}

#ifdef REVIVAL_NATIVE_WEB
static bool tls_arguments(unsigned char operation, const unsigned char *body, size_t size, char token[33])
{
    if (operation == MANAGEMENT_TLS_STATUS || operation == MANAGEMENT_TLS_IMPORT)
        return size == 0;
    json_t *object = json_loadb((const char *)body, size, JSON_REJECT_DUPLICATES, NULL);
    bool valid = false;
    if (json_is_object(object)) {
        bool token_required = operation == MANAGEMENT_TLS_CONFIRM || operation == MANAGEMENT_TLS_CANCEL;
        if (token_required) {
            json_t *value = json_object_get(object, "token");
            const char *text = json_string_value(value);
            valid = json_object_size(object) == 1 && text &&
                json_string_length(value) == 32 && web_hex(text, 32);
            if (valid) memcpy(token, text, 32);
        } else {
            valid = json_object_size(object) == 0;
        }
    }
    json_decref(object);
    return valid;
}

static bool app_arguments(unsigned char operation, const unsigned char *body, size_t size, char id[33])
{
    if (operation != MANAGEMENT_APP_ROLLBACK && operation != MANAGEMENT_APP_UNINSTALL)
        return size == 0;
    json_t *object = json_loadb((const char *)body, size, JSON_REJECT_DUPLICATES, NULL);
    json_t *value = json_object_get(object, "id");
    const char *name = json_string_value(value);
    size_t length = json_string_length(value);
    bool valid = json_object_size(object) == 1 && name && length > 0 && length <= 32 &&
        *name >= 'a' && *name <= 'z' &&
        strspn(name, "abcdefghijklmnopqrstuvwxyz0123456789-") == length;
    if (valid)
        memcpy(id, name, length);
    json_decref(object);
    return valid;
}

static bool update_arguments(unsigned char operation, const unsigned char *body, size_t size,
                             char argument[33], char offset[10])
{
    if (operation == MANAGEMENT_UPDATE_STATUS)
        return size == 0;
    if (operation == MANAGEMENT_UPDATE_CHUNK) {
        if (size < 34 || size > MANAGEMENT_SYSTEM_CHUNK_HEADER || body[32] != ':' ||
            !web_hex((const char *)body, 32) || (size > 34 && body[33] == '0'))
            return false;
        unsigned position = 0;
        for (size_t i = 33; i < size; i++) {
            if (body[i] < '0' || body[i] > '9')
                return false;
            position = position * 10 + (unsigned)(body[i] - '0');
        }
        if (position >= MANAGEMENT_SYSTEM_UPLOAD_LIMIT)
            return false;
        memcpy(argument, body, 32);
        snprintf(offset, 10, "%u", position);
        return true;
    }
    json_t *object = json_loadb((const char *)body, size, JSON_REJECT_DUPLICATES, NULL);
    bool valid = false;
    if (json_is_object(object) && operation == MANAGEMENT_UPDATE_CANCEL)
        valid = json_object_size(object) == 0;
    if (json_object_size(object) == 1) {
        if (operation == MANAGEMENT_UPDATE_BEGIN) {
            json_t *value = json_object_get(object, "size");
            json_int_t bytes = json_integer_value(value);
            valid = json_is_integer(value) && bytes > 0 && bytes <= MANAGEMENT_SYSTEM_UPLOAD_LIMIT;
            if (valid)
                snprintf(argument, 33, "%u", (unsigned)bytes);
        } else if (operation == MANAGEMENT_UPDATE_VERIFY || operation == MANAGEMENT_UPDATE_ARM) {
            json_t *value = json_object_get(object, "token");
            const char *name = json_string_value(value);
            valid = name && json_string_length(value) == 32 && web_hex(name, 32);
            if (valid)
                memcpy(argument, name, 32);
        }
    }
    json_decref(object);
    return valid;
}
#endif

static void handle_management(int client, unsigned char *request, size_t length, int file)
{
    static const char *operations[] = {
        [MANAGEMENT_NETWORK_STATUS] = "status",
        [MANAGEMENT_NETWORK_TRIAL] = "trial",
        [MANAGEMENT_NETWORK_CONFIRM] = "confirm",
        [MANAGEMENT_NETWORK_CANCEL] = "cancel",
        [MANAGEMENT_ACCESS_GET] = "get",
        [MANAGEMENT_ACCESS_CREATE] = "create",
        [MANAGEMENT_ACCESS_PERMISSION] = "permission",
        [MANAGEMENT_ACCESS_PASSWORD] = "password",
        [MANAGEMENT_ACCESS_REVOKE] = "revoke",
        [MANAGEMENT_ACCESS_SETUP] = "setup",
        [MANAGEMENT_SHARE_PERMISSIONS_GET] = "shares-view",
        [MANAGEMENT_SHARE_PERMISSIONS_SAVE] = "shares-apply",
        [MANAGEMENT_POWER_STATUS] = "status",
        [MANAGEMENT_POWER_PREPARE] = "prepare",
        [MANAGEMENT_POWER_REBOOT] = "reboot",
        [MANAGEMENT_POWER_POWEROFF] = "poweroff",
        [MANAGEMENT_REMOTE_STATUS] = "status",
        [MANAGEMENT_REMOTE_TRIAL] = "trial",
        [MANAGEMENT_REMOTE_CONFIRM] = "confirm",
        [MANAGEMENT_REMOTE_CANCEL] = "cancel",
        [MANAGEMENT_REMOTE_TELNET_PASSWORD] = "telnet-password",
        [MANAGEMENT_SFTP_DATA_GET] = "get",
        [MANAGEMENT_SFTP_DATA_SAVE] = "save",
        [MANAGEMENT_STORAGE_STATUS] = "status",
        [MANAGEMENT_STORAGE_INSPECT] = "inspect",
        [MANAGEMENT_SMART_DB] = "smart-db",
        [MANAGEMENT_SMART_UPDATE] = "smart-update",
        [MANAGEMENT_SMART_ROLLBACK] = "smart-rollback",
        [MANAGEMENT_SMART_SHORT_PAUSE] = "smart-short-pause",
        [MANAGEMENT_SMART_LONG_PAUSE] = "smart-long-pause",
        [MANAGEMENT_SMART_SHORT_RESUME] = "smart-short-resume",
        [MANAGEMENT_SMART_LONG_RESUME] = "smart-long-resume",
        [MANAGEMENT_STORAGE_IDENTIFY] = "identify",
        [MANAGEMENT_STORAGE_PLAN] = "plan",
        [MANAGEMENT_STORAGE_COMMIT] = "commit",
        [MANAGEMENT_ACCOUNTS_GET] = "get",
        [MANAGEMENT_ACCOUNT_CREATE] = "account-create",
        [MANAGEMENT_ACCOUNT_PASSWORD] = "account-password",
        [MANAGEMENT_ACCOUNT_LOCK] = "account-lock",
        [MANAGEMENT_ACCOUNT_REMOVE] = "account-remove",
        [MANAGEMENT_GROUP_CREATE] = "group-create",
        [MANAGEMENT_GROUP_MEMBERS] = "group-members",
        [MANAGEMENT_GROUP_REMOVE] = "group-remove",
        [MANAGEMENT_TORRENT_LIST] = "list",
        [MANAGEMENT_TORRENT_ADD] = "add",
        [MANAGEMENT_TORRENT_UPLOAD_FILE] = "add-file",
        [MANAGEMENT_TORRENT_INSPECT_FILE] = "inspect-file",
        [MANAGEMENT_TORRENT_PREPARE_MAGNET] = "prepare-magnet",
        [MANAGEMENT_TORRENT_INSPECT_MAGNET] = "inspect-magnet",
        [MANAGEMENT_TORRENT_APPLY_MAGNET] = "apply-magnet",
        [MANAGEMENT_TORRENT_PAUSE] = "pause",
        [MANAGEMENT_TORRENT_RESUME] = "resume",
        [MANAGEMENT_TORRENT_REMOVE] = "remove",
        [MANAGEMENT_TORRENT_RECHECK] = "recheck",
        [MANAGEMENT_TORRENT_PEERS] = "peers",
        [MANAGEMENT_TORRENT_QUEUE] = "queue",
        [MANAGEMENT_TORRENT_FILES] = "files",
        [MANAGEMENT_TORRENT_TRACKERS] = "trackers",
        [MANAGEMENT_TORRENT_PIECES] = "pieces",
        [MANAGEMENT_TORRENT_FILE_PRIORITY] = "file-priority",
        [MANAGEMENT_TORRENT_ANNOUNCE] = "announce",
        [MANAGEMENT_TORRENT_STOP] = "stop",
        [MANAGEMENT_TORRENT_CRYPTO_STATUS] = "crypto-status",
        [MANAGEMENT_TORRENT_NETWORK_STATUS] = "network-status",
        [MANAGEMENT_TLS_STATUS] = "get",
        [MANAGEMENT_TLS_RENEW] = "renew",
        [MANAGEMENT_TLS_IMPORT] = "import",
        [MANAGEMENT_TLS_RESTORE] = "restore",
        [MANAGEMENT_TLS_CONFIRM] = "confirm",
        [MANAGEMENT_TLS_CANCEL] = "cancel",
        [MANAGEMENT_NATIVE_NETWORK_STATUS] = "native-status",
        [MANAGEMENT_NATIVE_NETWORK_TRIAL] = "native-trial",
        [MANAGEMENT_NATIVE_NETWORK_CONFIRM] = "native-confirm",
        [MANAGEMENT_NATIVE_NETWORK_CANCEL] = "native-cancel",
        [MANAGEMENT_APP_LIST] = "list",
        [MANAGEMENT_APP_INSPECT] = "inspect",
        [MANAGEMENT_APP_INSTALL] = "install",
        [MANAGEMENT_APP_ROLLBACK] = "rollback",
        [MANAGEMENT_APP_UNINSTALL] = "uninstall",
        [MANAGEMENT_UPDATE_STATUS] = "status",
        [MANAGEMENT_UPDATE_BEGIN] = "begin",
        [MANAGEMENT_UPDATE_CHUNK] = "append",
        [MANAGEMENT_UPDATE_VERIFY] = "verify",
        [MANAGEMENT_UPDATE_ARM] = "arm",
        [MANAGEMENT_UPDATE_CANCEL] = "cancel",
        [MANAGEMENT_AMULE_STATUS] = "status",
        [MANAGEMENT_AMULE_SUMMARY] = "summary",
        [MANAGEMENT_AMULE_PORTS] = "ports",
        [MANAGEMENT_AMULE_START] = "start-web",
        [MANAGEMENT_AMULE_STOP] = "stop-web",
        [MANAGEMENT_AMULE_RESTART] = "restart-web",
        [MANAGEMENT_MEDIA_STATUS] = "status",
        [MANAGEMENT_MEDIA_START] = "start",
        [MANAGEMENT_MEDIA_STOP] = "stop",
        [MANAGEMENT_MEDIA_RESTART] = "restart",
        [MANAGEMENT_MEDIA_INDEX] = "index",
        [MANAGEMENT_MEDIA_LOG] = "log",
        [MANAGEMENT_MEDIA_CATALOG] = "catalog",
    };
    unsigned char operation = request[1];
    const unsigned upload = management_upload_limit(operation);
    const bool torrent_file = management_torrent_file(operation);
    const bool empty_body = management_read(operation) || (upload && operation != MANAGEMENT_UPDATE_CHUNK);
    if (length < MANAGEMENT_HEADER_SIZE || length > MANAGEMENT_HEADER_SIZE + management_body_limit(operation) ||
        operation < MANAGEMENT_NETWORK_STATUS || operation >= MANAGEMENT_OPERATION_COUNT ||
        (!torrent_file && (empty_body ? length != MANAGEMENT_HEADER_SIZE : length == MANAGEMENT_HEADER_SIZE)) ||
        (upload && !valid_upload(file, upload))) {
        config_error(client, CONFIG_INVALID);
        return;
    }

    char *address = (char *)request + 2;
    bool network = management_network(operation);
    bool native_network = management_native_network(operation);
    bool listing = operation == MANAGEMENT_TORRENT_LIST;
    bool catalog = operation == MANAGEMENT_MEDIA_CATALOG;
    size_t address_length = strnlen(address, MANAGEMENT_IPV4_SIZE);
    struct in_addr ipv4;
    const unsigned char *body = request + MANAGEMENT_HEADER_SIZE;
    size_t body_length = length - MANAGEMENT_HEADER_SIZE;
    char endpoint[INET_ADDRSTRLEN], port_text[6];
    if (native_network) {
        memcpy(&ipv4.s_addr, address, sizeof(ipv4.s_addr));
        unsigned port = ((unsigned)request[6] << 8) | request[7];
        if (port < 1024 || !inet_ntop(AF_INET, &ipv4, endpoint, sizeof(endpoint))) {
            config_error(client, CONFIG_INVALID);
            return;
        }
        snprintf(port_text, sizeof(port_text), "%u", port);
        address_length = 6;
    } else if (address_length == MANAGEMENT_IPV4_SIZE ||
               (network ? inet_pton(AF_INET, address, &ipv4) != 1 :
                listing ? address_length && !management_torrent_offset(address) :
                catalog ? address_length && !management_media_cursor(address) : address_length != 0)) {
        config_error(client, CONFIG_INVALID);
        return;
    }
    if (memchr(body, 0, body_length)) {
        config_error(client, CONFIG_INVALID);
        return;
    }
    for (size_t index = address_length; index < MANAGEMENT_IPV4_SIZE; index++) {
        if (address[index]) {
            config_error(client, CONFIG_INVALID);
            return;
        }
    }

    if (operation == MANAGEMENT_STORAGE_ALERT_ACK || operation == MANAGEMENT_STORAGE_CLEAR_HISTORY ||
        operation == MANAGEMENT_LOGS || operation == MANAGEMENT_LOGS_CLEAR_VIEW) {
        const char *action = operation == MANAGEMENT_STORAGE_ALERT_ACK ? "storage-acknowledge" :
                             operation == MANAGEMENT_STORAGE_CLEAR_HISTORY ? "storage-clear-history" :
                             operation == MANAGEMENT_LOGS_CLEAR_VIEW ? "logs-clear-view" : "logs-view";
        char *const args[] = {"revivalctl", "--rpc", (char *)action, NULL};
        run_json_tool(client, "/usr/sbin/revivalctl", args, body, body_length,
                      TOOL_CONFIG, CONFIG_MAX_REPLY, -1);
        return;
    }

    char token[33] = {0};
    char offset[10] = {0};
    bool apps = management_apps(operation);
    bool update = management_update(operation);
    bool amule = management_amule(operation);
    bool media = management_media(operation);
    if ((amule || media || management_smart(operation)) && !management_read(operation) &&
        (body_length != 2 || memcmp(body, "{}", 2))) {
        config_error(client, CONFIG_INVALID);
        return;
    }
    if (management_tls(operation) || apps || update) {
#ifdef REVIVAL_NATIVE_WEB
        if (!(update ? update_arguments(operation, body, body_length, token, offset) :
              apps ? app_arguments(operation, body, body_length, token) :
                     tls_arguments(operation, body, body_length, token))) {
#endif
            config_error(client, CONFIG_INVALID);
            return;
#ifdef REVIVAL_NATIVE_WEB
        }
#endif
    }
    const char *path = network || native_network ? "/usr/libexec/revival/network-change" : "/usr/sbin/revival-access";
    if (management_power(operation))
        path = "/usr/libexec/revival/power-action";
    else if (operation >= MANAGEMENT_REMOTE_STATUS && operation <= MANAGEMENT_REMOTE_TELNET_PASSWORD)
        path = "/usr/libexec/revival/remote-access";
    else if ((operation >= MANAGEMENT_STORAGE_STATUS && operation <= MANAGEMENT_STORAGE_COMMIT) ||
             operation == MANAGEMENT_STORAGE_IDENTIFY)
        path = "/usr/libexec/revival/storage-layout";
    else if (management_smart(operation))
        path = "/usr/libexec/revival/smart-admin";
    else if (management_accounts(operation))
        path = "/usr/sbin/revival-accounts";
    else if (management_sftp_data(operation))
        path = "/usr/sbin/revival-sftp-data";
    else if (operation == MANAGEMENT_TORRENT_CRYPTO_STATUS || operation == MANAGEMENT_TORRENT_NETWORK_STATUS)
        path = "/etc/init.d/S53revival-rtorrent";
    else if (management_torrents(operation))
        path = "/usr/sbin/revival-torrents";
    else if (management_tls(operation))
        path = "/usr/sbin/revival-web-tls";
    else if (apps)
        path = "/usr/sbin/revival-apps";
    else if (update)
        path = "/usr/sbin/revival-system-update";
    else if (amule)
        path = "/usr/sbin/revival-amule";
    else if (media)
        path = "/usr/sbin/revival-media";
    bool torrent = management_torrents(operation);
    char torrent_options[MANAGEMENT_TORRENT_OPTIONS + 1];
    char *argument = native_network ? endpoint :
        (network || ((listing || catalog) && address_length)) ? address : *token ? token : NULL;
    if (torrent_file && body_length) {
        memcpy(torrent_options, body, body_length);
        torrent_options[body_length] = '\0';
        argument = torrent_options;
    }
    char *const args[] = {"busybox", "timeout", "-k", "3",
                          (torrent_file || operation == MANAGEMENT_TORRENT_INSPECT_MAGNET ||
                           operation == MANAGEMENT_TORRENT_APPLY_MAGNET ||
                           operation == MANAGEMENT_TORRENT_REMOVE) ? "60" :
                          (operation == MANAGEMENT_TORRENT_ADD || operation == MANAGEMENT_TORRENT_PREPARE_MAGNET) ? "16" :
                          operation == MANAGEMENT_STORAGE_IDENTIFY ? "30" :
                          (operation == MANAGEMENT_SMART_UPDATE || operation == MANAGEMENT_SMART_ROLLBACK) ? "25" :
                          torrent ? "12" : catalog ? "5" : "120", (char *)path,
                          (char *)operations[operation], argument, native_network ? port_text : *offset ? offset : NULL, NULL};
    run_json_tool(client, "/bin/busybox", args, body, body_length,
                  apps || update || amule || media || management_smart(operation) ? TOOL_APPS : torrent ? TOOL_TORRENTS : TOOL_MANAGEMENT,
                  management_reply_limit(operation), file);
    explicit_bzero(request, length);
}

static ssize_t receive_request(int client, unsigned char *request, size_t capacity, int *upload)
{
    struct iovec part = {request, capacity};
    union {
        struct cmsghdr align;
        unsigned char data[CMSG_SPACE(sizeof(int))];
    } ancillary = {0};
    struct msghdr message = {.msg_iov = &part, .msg_iovlen = 1,
                             .msg_control = ancillary.data, .msg_controllen = sizeof(ancillary.data)};
    ssize_t count = recvmsg(client, &message, MSG_CMSG_CLOEXEC);
    if (count < 0)
        return -1;
    bool valid = !(message.msg_flags & (MSG_TRUNC | MSG_CTRUNC));
    for (struct cmsghdr *header = CMSG_FIRSTHDR(&message); header;
         header = CMSG_NXTHDR(&message, header)) {
        if (header->cmsg_level != SOL_SOCKET || header->cmsg_type != SCM_RIGHTS) {
            valid = false;
            continue;
        }
        size_t length = header->cmsg_len - CMSG_LEN(0);
        for (size_t index = 0; index + sizeof(int) <= length; index += sizeof(int)) {
            int file;
            memcpy(&file, CMSG_DATA(header) + index, sizeof(file));
            if (*upload >= 0) {
                close(file);
                valid = false;
            } else {
                *upload = file;
            }
        }
    }
    return valid ? count : -1;
}

#ifdef REVIVAL_NATIVE_WEB
static void handle_files(int client, const unsigned char *request, size_t length)
{
    struct web_principal principal;
    if (!web_file_principal(request, &principal)) {
        unsigned char reply = ADMIN_DENIED;
        (void)send(client, &reply, sizeof(reply), MSG_DONTWAIT | MSG_NOSIGNAL);
        return;
    }
    static const char *const operations[] = {"list", "rename", "move", "delete", "mkdir"};
    char uid[24];
    snprintf(uid, sizeof(uid), "%ju", (uintmax_t)principal.uid);
    char *const args[] = {"busybox", "timeout", "-k", "2", "30",
        "/usr/libexec/revival/revival-files", (char *)operations[request[1] - WEB_FILES_LIST],
        principal.name, uid, principal.administrator ? "1" : "0", NULL};
    run_json_tool(client, "/bin/busybox", args, request + WEB_HEADER, length - WEB_HEADER, TOOL_FILES,
                  WEB_FILES_REPLY, -1);
}
#endif

static void handle(int client, uid_t uid, gid_t gid, uid_t native_uid)
{
    struct ucred peer = {0};
    socklen_t credentials_size = sizeof(peer);
    struct timeval timeout = {.tv_sec = 2};
    enum {
        MAX_REQUEST = 2 + CONFIG_DOMAIN_SIZE + CONFIG_MAX_BODY,
        MAX_RECEIVE = MANAGEMENT_HEADER_SIZE + MANAGEMENT_SHARE_PERMISSIONS_BODY,
    };
#ifdef REVIVAL_NATIVE_WEB
    unsigned char request[WEB_HEADER + MAX_RECEIVE] = {0};
#else
    unsigned char request[MAX_RECEIVE] = {0};
#endif
    unsigned char reply = ADMIN_DENIED;
    int file = -1;
    bool authenticated_native = false;
    if (getsockopt(client, SOL_SOCKET, SO_PEERCRED, &peer, &credentials_size) == 0 &&
        credentials_size == sizeof(peer) && peer.gid == gid &&
        (peer.uid == uid || (native_uid && peer.uid == native_uid))) {
        reply = ADMIN_INVALID;
        if (setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) == 0) {
            ssize_t size = receive_request(client, request, sizeof(request), &file);
            if (size < 0 || size > (ssize_t)sizeof(request))
                goto respond;
#ifdef REVIVAL_NATIVE_WEB
            if (peer.uid == native_uid) {
                reply = ADMIN_DENIED;
                if (size < WEB_HEADER || request[0] != WEB_VERSION || stopping)
                    goto respond;
                if (request[1] >= WEB_FILES_LIST && request[1] <= WEB_FILES_MKDIR) {
                    if (file >= 0 || size <= WEB_HEADER || size > WEB_HEADER + CONFIG_MAX_BODY)
                        goto respond;
                    handle_files(client, request, (size_t)size);
                    explicit_bzero(request, sizeof(request));
                    return;
                }
                if (request[1] != WEB_DISPATCH) {
                    if (file >= 0)
                        goto respond;
                    web_session_request(client, request, (size_t)size);
                    explicit_bzero(request, sizeof(request));
                    return;
                }
                if (size < WEB_HEADER + 2 || !web_authorized(request))
                    goto respond;
                authenticated_native = true;
                size -= WEB_HEADER;
                memmove(request, request + WEB_HEADER, (size_t)size);
                /* A native session always carries the extended network endpoint proof. */
                if (request[0] == MANAGEMENT_VERSION && management_network(request[1]) &&
                    request[1] != MANAGEMENT_NETWORK_STATUS)
                    goto respond;
                reply = ADMIN_INVALID;
            }
#endif
            bool management = size >= 2 && request[0] == MANAGEMENT_VERSION;
            bool upload = management && management_upload_limit(request[1]);
            if (management && (management_tls(request[1]) || management_native_network(request[1]) ||
                               management_apps(request[1]) || management_update(request[1]) ||
                               management_sftp_data(request[1]) ||
                               request[1] == MANAGEMENT_STORAGE_ALERT_ACK ||
                               request[1] == MANAGEMENT_STORAGE_IDENTIFY ||
                               management_smart(request[1])) && !authenticated_native) {
                reply = ADMIN_DENIED;
                goto respond;
            }
            if ((!management && size > MAX_REQUEST) || (file >= 0) != upload)
                goto respond;
            if (size > 0 && request[0] == CONFIG_RPC_VERSION && !stopping) {
                handle_config(client, request, (size_t)size);
                return;
            }
            if (size > 0 && request[0] == MANAGEMENT_VERSION && !stopping) {
                handle_management(client, request, (size_t)size, file);
                if (file >= 0)
                    close(file);
                return;
            }
            if (size == 2 && request[0] == ADMIN_VERSION && request[1] >= ADMIN_CAPABILITIES &&
                request[1] < ADMIN_OPERATION_COUNT && !stopping)
                reply = run_operation(request[1]);
        }
    }
respond:
    if (file >= 0)
        close(file);
    if (request[1] != ADMIN_CAPABILITIES)
        syslog(LOG_NOTICE, "operation=%u result=%u app_uid=%ju", request[1], reply, (uintmax_t)peer.uid);
    explicit_bzero(request, sizeof(request));
    (void)send(client, &reply, sizeof(reply), MSG_DONTWAIT | MSG_NOSIGNAL);
}

int main(int argc, char **argv)
{
    if (argc < 3 || argc > 4 || geteuid() != 0)
        return EXIT_FAILURE;
    uintmax_t uid = number(argv[1]);
    uintmax_t gid = number(argv[2]);
    uintmax_t native = 0;
#ifdef REVIVAL_NATIVE_WEB
    if (argc == 4) {
        native = number(argv[3]);
        if ((uid_t)native != native || native == (uid_t)-1 || native == uid ||
            prctl(PR_SET_DUMPABLE, 0) < 0)
            return EXIT_FAILURE;
    }
#else
    if (argc != 3)
        return EXIT_FAILURE;
#endif
    if ((uid_t)uid != uid || (gid_t)gid != gid || uid == (uid_t)-1 || gid == (gid_t)-1)
        return EXIT_FAILURE;

    struct stat directory;
    if (lstat(REVIVAL_ADMIN_RUNTIME, &directory) != 0 || !S_ISDIR(directory.st_mode) ||
        directory.st_uid != 0 || directory.st_gid != (gid_t)gid || (directory.st_mode & 07777) != 0750)
        return EXIT_FAILURE;

    struct sigaction action = {.sa_handler = request_stop};
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, NULL) < 0 || sigaction(SIGINT, &action, NULL) < 0)
        return EXIT_FAILURE;

    int server = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    if (server < 0)
        return EXIT_FAILURE;
    struct sockaddr_un address = {.sun_family = AF_UNIX, .sun_path = ADMIN_SOCKET};
    umask(0117);
    if (bind(server, (struct sockaddr *)&address, sizeof(address)) != 0)
        return EXIT_FAILURE;
    int result = EXIT_FAILURE;
    if (chown(ADMIN_SOCKET, 0, (gid_t)gid) == 0 && listen(server, 4) == 0) {
        openlog("revival-admin", LOG_NDELAY | LOG_PID, LOG_AUTHPRIV);
        result = EXIT_SUCCESS;
        while (!stopping) {
            int client = accept4(server, NULL, NULL, SOCK_CLOEXEC);
            if (client < 0) {
                if (errno == EINTR)
                    continue;
                result = EXIT_FAILURE;
                break;
            }
            handle(client, (uid_t)uid, (gid_t)gid, (uid_t)native);
            close(client);
        }
        closelog();
    }
    close(server);
    unlink(ADMIN_SOCKET);
    return result;
}
