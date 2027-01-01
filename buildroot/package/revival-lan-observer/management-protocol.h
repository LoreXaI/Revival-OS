#ifndef REVIVAL_MANAGEMENT_PROTOCOL_H
#define REVIVAL_MANAGEMENT_PROTOCOL_H

#include "config-protocol.h"
#include <stdbool.h>

#define MANAGEMENT_ACCOUNTS_REPLY 20480
#define MANAGEMENT_SHARE_PERMISSIONS_BODY 24576
#define MANAGEMENT_SHARE_PERMISSIONS_REPLY 32768
#define MANAGEMENT_TORRENT_UPLOAD (8 * 1024 * 1024)
#define MANAGEMENT_TORRENT_OPTIONS 1024
#define MANAGEMENT_APP_UPLOAD (8 * 1024 * 1024)
#define MANAGEMENT_TLS_UPLOAD (32 * 1024)
#define MANAGEMENT_SYSTEM_CHUNK_SIZE (2 * 1024 * 1024)
#define MANAGEMENT_SYSTEM_UPLOAD_LIMIT (96 * 1024 * 1024)
#define MANAGEMENT_SYSTEM_CHUNK_HEADER 42
#define MANAGEMENT_UPLOAD_SEALS (F_SEAL_SEAL | F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_WRITE)

#define MANAGEMENT_VERSION 3
#define MANAGEMENT_IPV4_SIZE 16
#define MANAGEMENT_HEADER_SIZE (2 + MANAGEMENT_IPV4_SIZE)

enum management_operation {
    MANAGEMENT_NETWORK_STATUS = 1,
    MANAGEMENT_NETWORK_TRIAL,
    MANAGEMENT_NETWORK_CONFIRM,
    MANAGEMENT_NETWORK_CANCEL,
    MANAGEMENT_ACCESS_GET,
    MANAGEMENT_ACCESS_CREATE,
    MANAGEMENT_ACCESS_PERMISSION,
    MANAGEMENT_ACCESS_PASSWORD,
    MANAGEMENT_ACCESS_REVOKE,
    MANAGEMENT_LOGS,
    MANAGEMENT_POWER_STATUS,
    MANAGEMENT_POWER_PREPARE,
    MANAGEMENT_POWER_REBOOT,
    MANAGEMENT_REMOTE_STATUS,
    MANAGEMENT_REMOTE_TRIAL,
    MANAGEMENT_REMOTE_CONFIRM,
    MANAGEMENT_REMOTE_CANCEL,
    MANAGEMENT_REMOTE_TELNET_PASSWORD,
    MANAGEMENT_STORAGE_STATUS,
    MANAGEMENT_STORAGE_INSPECT,
    MANAGEMENT_STORAGE_PLAN,
    MANAGEMENT_STORAGE_COMMIT,
    MANAGEMENT_ACCOUNTS_GET,
    MANAGEMENT_ACCOUNT_CREATE,
    MANAGEMENT_ACCOUNT_PASSWORD,
    MANAGEMENT_ACCOUNT_LOCK,
    MANAGEMENT_ACCOUNT_REMOVE,
    MANAGEMENT_GROUP_CREATE,
    MANAGEMENT_GROUP_MEMBERS,
    MANAGEMENT_GROUP_REMOVE,
    MANAGEMENT_TORRENT_LIST,
    MANAGEMENT_TORRENT_ADD,
    MANAGEMENT_TORRENT_UPLOAD_FILE,
    MANAGEMENT_TORRENT_PAUSE,
    MANAGEMENT_TORRENT_RESUME,
    MANAGEMENT_TORRENT_REMOVE,
    MANAGEMENT_TORRENT_RECHECK,
    MANAGEMENT_TORRENT_PEERS,
    MANAGEMENT_TORRENT_QUEUE,
    MANAGEMENT_TLS_STATUS,
    MANAGEMENT_TLS_RENEW,
    MANAGEMENT_TLS_IMPORT,
    MANAGEMENT_TLS_RESTORE,
    MANAGEMENT_TLS_CONFIRM,
    MANAGEMENT_TLS_CANCEL,
    MANAGEMENT_TORRENT_CRYPTO_STATUS,
    MANAGEMENT_NATIVE_NETWORK_STATUS,
    MANAGEMENT_NATIVE_NETWORK_TRIAL,
    MANAGEMENT_NATIVE_NETWORK_CONFIRM,
    MANAGEMENT_NATIVE_NETWORK_CANCEL,
    MANAGEMENT_POWER_POWEROFF,
    MANAGEMENT_TORRENT_FILES,
    MANAGEMENT_TORRENT_TRACKERS,
    MANAGEMENT_TORRENT_PIECES,
    MANAGEMENT_TORRENT_FILE_PRIORITY,
    MANAGEMENT_TORRENT_ANNOUNCE,
    MANAGEMENT_TORRENT_STOP,
    MANAGEMENT_TORRENT_NETWORK_STATUS,
    MANAGEMENT_APP_LIST,
    MANAGEMENT_APP_INSPECT,
    MANAGEMENT_APP_INSTALL,
    MANAGEMENT_APP_ROLLBACK,
    MANAGEMENT_APP_UNINSTALL,
    MANAGEMENT_UPDATE_STATUS,
    MANAGEMENT_UPDATE_BEGIN,
    MANAGEMENT_UPDATE_CHUNK,
    MANAGEMENT_UPDATE_VERIFY,
    MANAGEMENT_UPDATE_ARM,
    MANAGEMENT_UPDATE_CANCEL,
    MANAGEMENT_AMULE_STATUS,
    MANAGEMENT_AMULE_START,
    MANAGEMENT_AMULE_STOP,
    MANAGEMENT_AMULE_RESTART,
    MANAGEMENT_MEDIA_STATUS,
    MANAGEMENT_MEDIA_START,
    MANAGEMENT_MEDIA_STOP,
    MANAGEMENT_MEDIA_RESTART,
    MANAGEMENT_MEDIA_INDEX,
    MANAGEMENT_MEDIA_LOG,
    MANAGEMENT_MEDIA_CATALOG,
    MANAGEMENT_SHARE_PERMISSIONS_GET,
    MANAGEMENT_SHARE_PERMISSIONS_SAVE,
    MANAGEMENT_AMULE_SUMMARY,
    MANAGEMENT_AMULE_PORTS,
    MANAGEMENT_STORAGE_ALERT_ACK,
    MANAGEMENT_SFTP_DATA_GET,
    MANAGEMENT_SFTP_DATA_SAVE,
    MANAGEMENT_TORRENT_INSPECT_FILE,
    MANAGEMENT_TORRENT_PREPARE_MAGNET,
    MANAGEMENT_TORRENT_INSPECT_MAGNET,
    MANAGEMENT_TORRENT_APPLY_MAGNET,
    MANAGEMENT_LOGS_CLEAR_VIEW,
    MANAGEMENT_STORAGE_CLEAR_HISTORY,
    MANAGEMENT_ACCESS_SETUP,
    MANAGEMENT_STORAGE_IDENTIFY,
    MANAGEMENT_SMART_DB,
    MANAGEMENT_SMART_UPDATE,
    MANAGEMENT_SMART_ROLLBACK,
    MANAGEMENT_SMART_SHORT_PAUSE,
    MANAGEMENT_SMART_LONG_PAUSE,
    MANAGEMENT_SMART_SHORT_RESUME,
    MANAGEMENT_SMART_LONG_RESUME,
    MANAGEMENT_OPERATION_COUNT
};

static inline bool management_smart(unsigned char operation)
{
    return operation >= MANAGEMENT_SMART_DB && operation <= MANAGEMENT_SMART_LONG_RESUME;
}

static inline bool management_apps(unsigned char operation)
{
    return operation >= MANAGEMENT_APP_LIST && operation <= MANAGEMENT_APP_UNINSTALL;
}

static inline bool management_update(unsigned char operation)
{
    return operation >= MANAGEMENT_UPDATE_STATUS && operation <= MANAGEMENT_UPDATE_CANCEL;
}

static inline bool management_amule(unsigned char operation)
{
    return (operation >= MANAGEMENT_AMULE_STATUS && operation <= MANAGEMENT_AMULE_RESTART) ||
           operation == MANAGEMENT_AMULE_SUMMARY || operation == MANAGEMENT_AMULE_PORTS;
}

static inline bool management_media(unsigned char operation)
{
    return operation >= MANAGEMENT_MEDIA_STATUS && operation <= MANAGEMENT_MEDIA_CATALOG;
}

static inline bool management_media_cursor(const char *text)
{
    unsigned digits = 0;
    while (*text >= '0' && *text <= '9' && digits < 15) {
        text++;
        digits++;
    }
    return digits && !*text;
}

static inline bool management_tls(unsigned char operation)
{
    return operation >= MANAGEMENT_TLS_STATUS && operation <= MANAGEMENT_TLS_CANCEL;
}

static inline bool management_torrent_file(unsigned char operation)
{
    return operation == MANAGEMENT_TORRENT_UPLOAD_FILE || operation == MANAGEMENT_TORRENT_INSPECT_FILE;
}

static inline unsigned management_upload_limit(unsigned char operation)
{
    if (management_torrent_file(operation)) return MANAGEMENT_TORRENT_UPLOAD;
    if (operation == MANAGEMENT_TLS_IMPORT) return MANAGEMENT_TLS_UPLOAD;
    if (operation == MANAGEMENT_APP_INSPECT || operation == MANAGEMENT_APP_INSTALL) return MANAGEMENT_APP_UPLOAD;
    if (operation == MANAGEMENT_UPDATE_CHUNK) return MANAGEMENT_SYSTEM_CHUNK_SIZE;
    return 0;
}

static inline bool management_torrent_offset(const char *value)
{
    unsigned count = 0;
    unsigned offset = 0;
    while (*value >= '0' && *value <= '9' && count < 7) {
        offset = offset * 10 + (unsigned)(*value++ - '0');
        count++;
    }
    return count && !*value && offset <= 1000000;
}

static inline bool management_torrents(unsigned char operation)
{
    return (operation >= MANAGEMENT_TORRENT_LIST && operation <= MANAGEMENT_TORRENT_QUEUE) ||
           (operation >= MANAGEMENT_TORRENT_FILES && operation <= MANAGEMENT_TORRENT_STOP) ||
           (operation >= MANAGEMENT_TORRENT_INSPECT_FILE && operation <= MANAGEMENT_TORRENT_APPLY_MAGNET) ||
           operation == MANAGEMENT_TORRENT_CRYPTO_STATUS || operation == MANAGEMENT_TORRENT_NETWORK_STATUS;
}

static inline bool management_accounts(unsigned char operation)
{
    return operation >= MANAGEMENT_ACCOUNTS_GET && operation <= MANAGEMENT_GROUP_REMOVE;
}

static inline bool management_sftp_data(unsigned char operation)
{
    return operation == MANAGEMENT_SFTP_DATA_GET || operation == MANAGEMENT_SFTP_DATA_SAVE;
}

static inline unsigned management_reply_limit(unsigned char operation)
{
    if (operation == MANAGEMENT_SHARE_PERMISSIONS_GET || operation == MANAGEMENT_SHARE_PERMISSIONS_SAVE ||
        operation == MANAGEMENT_SFTP_DATA_GET || operation == MANAGEMENT_SFTP_DATA_SAVE)
        return MANAGEMENT_SHARE_PERMISSIONS_REPLY;
    return management_accounts(operation) || management_apps(operation) ?
        MANAGEMENT_ACCOUNTS_REPLY : CONFIG_MAX_REPLY;
}

static inline unsigned management_body_limit(unsigned char operation)
{
    if (management_torrent_file(operation))
        return MANAGEMENT_TORRENT_OPTIONS;
    return operation == MANAGEMENT_SHARE_PERMISSIONS_SAVE || operation == MANAGEMENT_SFTP_DATA_SAVE ?
        MANAGEMENT_SHARE_PERMISSIONS_BODY : CONFIG_MAX_BODY;
}

static inline bool management_network(unsigned char operation)
{
    return operation >= MANAGEMENT_NETWORK_STATUS && operation <= MANAGEMENT_NETWORK_CANCEL;
}

static inline bool management_native_network(unsigned char operation)
{
    return operation >= MANAGEMENT_NATIVE_NETWORK_STATUS && operation <= MANAGEMENT_NATIVE_NETWORK_CANCEL;
}

static inline bool management_read(unsigned char operation)
{
    return operation == MANAGEMENT_NETWORK_STATUS || operation == MANAGEMENT_ACCESS_GET ||
           operation == MANAGEMENT_SHARE_PERMISSIONS_GET || operation == MANAGEMENT_SMART_DB ||
           operation == MANAGEMENT_LOGS || operation == MANAGEMENT_POWER_STATUS ||
           operation == MANAGEMENT_REMOTE_STATUS || operation == MANAGEMENT_STORAGE_STATUS ||
           operation == MANAGEMENT_ACCOUNTS_GET || operation == MANAGEMENT_TORRENT_LIST ||
           operation == MANAGEMENT_TLS_STATUS || operation == MANAGEMENT_TORRENT_CRYPTO_STATUS ||
           operation == MANAGEMENT_TORRENT_NETWORK_STATUS ||
           operation == MANAGEMENT_NATIVE_NETWORK_STATUS || operation == MANAGEMENT_APP_LIST ||
           operation == MANAGEMENT_UPDATE_STATUS || operation == MANAGEMENT_AMULE_STATUS ||
           operation == MANAGEMENT_AMULE_SUMMARY || operation == MANAGEMENT_AMULE_PORTS ||
           operation == MANAGEMENT_MEDIA_STATUS || operation == MANAGEMENT_MEDIA_LOG ||
           operation == MANAGEMENT_MEDIA_CATALOG || operation == MANAGEMENT_SFTP_DATA_GET;
}

static inline bool management_power(unsigned char operation)
{
    return (operation >= MANAGEMENT_POWER_STATUS && operation <= MANAGEMENT_POWER_REBOOT) ||
           operation == MANAGEMENT_POWER_POWEROFF;
}

static inline bool management_queued(unsigned char operation)
{
    return operation == MANAGEMENT_POWER_PREPARE || operation == MANAGEMENT_POWER_REBOOT ||
           operation == MANAGEMENT_POWER_POWEROFF || operation == MANAGEMENT_STORAGE_COMMIT ||
           operation == MANAGEMENT_UPDATE_VERIFY || operation == MANAGEMENT_UPDATE_ARM ||
           operation == MANAGEMENT_AMULE_START || operation == MANAGEMENT_AMULE_STOP ||
           operation == MANAGEMENT_AMULE_RESTART;
}

#endif
