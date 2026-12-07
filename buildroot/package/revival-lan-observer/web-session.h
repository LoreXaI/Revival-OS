#ifndef REVIVAL_WEB_SESSION_H
#define REVIVAL_WEB_SESSION_H

#include <stdbool.h>
#include <stddef.h>
#include <sys/types.h>

#define WEB_VERSION 4
#define WEB_TOKEN_SIZE 64
#define WEB_NAME_SIZE 32
#define WEB_SECRET_SIZE 128
#define WEB_MAX_BODY 1024
#define WEB_HEADER (2 + WEB_TOKEN_SIZE)
#define WEB_COOKIE "__Host-revival-session"
#define WEB_LISTENER_ADDRESS 16
#define WEB_LISTENER_PORT 6
#define WEB_LISTENER_CONTEXT (WEB_LISTENER_ADDRESS + WEB_LISTENER_PORT)
#define WEB_FILES_REPLY 65536

enum web_operation {
    WEB_STATUS = 1, WEB_LOGIN, WEB_LOGOUT, WEB_PASSWORD, WEB_DISPATCH,
    WEB_LISTENER_STATUS, WEB_LISTENER_TRIAL, WEB_LISTENER_CONFIRM, WEB_LISTENER_CANCEL,
    WEB_FILES_LIST, WEB_FILES_RENAME, WEB_FILES_MOVE, WEB_FILES_DELETE, WEB_FILES_MKDIR,
};

enum web_result {
    WEB_OK = 1, WEB_DENIED, WEB_LIMIT, WEB_UNAVAILABLE, WEB_INVALID, WEB_CONFLICT,
};

struct web_reply {
    unsigned char result;
    unsigned char default_password;
    unsigned char administrator;
    char user[WEB_NAME_SIZE + 1];
    char token[WEB_TOKEN_SIZE + 1];
};

struct web_principal {
    char name[WEB_NAME_SIZE + 1];
    uid_t uid;
    bool administrator;
};

static inline bool web_hex(const char *value, size_t size)
{
    for (size_t i = 0; i < size; ++i)
        if ((value[i] < '0' || value[i] > '9') && (value[i] < 'a' || value[i] > 'f'))
            return false;
    return true;
}

bool web_authorized(const unsigned char request[WEB_HEADER]);
bool web_file_principal(const unsigned char request[WEB_HEADER], struct web_principal *principal);
void web_session_request(int client, const unsigned char *request, size_t size);

#endif
