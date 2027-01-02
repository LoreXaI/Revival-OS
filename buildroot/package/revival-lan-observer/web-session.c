#define _GNU_SOURCE
#include "web-session.h"
#include "../../full-system/access/native-ids.h"

#include <crypt.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <jansson.h>
#include <openssl/crypto.h>
#include <openssl/sha.h>
#include <pwd.h>
#include <shadow.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/random.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef WEB_PUBLICATION_RUNTIME
#define WEB_PUBLICATION_RUNTIME "/run/revival-accounts"
#endif
#ifndef WEB_ACCOUNTS
#define WEB_ACCOUNTS "/usr/sbin/revival-accounts"
#endif

#define WEB_SESSION_COUNT 8
#define WEB_IDLE (12 * 60 * 60)
#define WEB_LIFETIME (24 * 60 * 60)
#define WEB_LOGIN_LIMIT 5

struct account_identity {
    uid_t uid;
    bool administrator;
    unsigned char credential[SHA256_DIGEST_LENGTH];
};

struct session {
    char token[WEB_TOKEN_SIZE];
    char user[WEB_NAME_SIZE + 1];
    struct account_identity identity;
    time_t until, idle;
    bool default_password;
};

static struct session sessions[WEB_SESSION_COUNT];
static time_t login_window;
static unsigned int login_attempts;

static time_t current_time(void)
{
    struct timespec now;
    return clock_gettime(CLOCK_MONOTONIC, &now) == 0 ? now.tv_sec : -1;
}

static int wait_child(pid_t pid)
{
    int status;
    pid_t result;
    do { result = waitpid(pid, &status, 0); } while (result < 0 && errno == EINTR);
    return result == pid && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static int publication_lock(void)
{
    int parent = open(WEB_PUBLICATION_RUNTIME, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (parent < 0)
        return -1;
    struct stat info;
    int lock = -1;
    if (fstat(parent, &info) == 0 && info.st_uid == 0 && info.st_gid == 0 &&
        (info.st_mode & 07777) == 0700)
        lock = openat(parent, "publish.lock", O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    close(parent);
    if (lock >= 0 && (fstat(lock, &info) < 0 || !S_ISREG(info.st_mode) ||
        info.st_uid != 0 || info.st_gid != 0 || info.st_nlink != 1 ||
        (info.st_mode & 07777) != 0600 || flock(lock, LOCK_SH | LOCK_NB) < 0)) {
        close(lock);
        lock = -1;
    }
    return lock;
}

static int run_tool(const char *path, char *const args[], int input, int output)
{
    pid_t pid = fork();
    if (pid < 0)
        return -1;
    if (pid == 0) {
        int null = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (null < 0 || dup2(input < 0 ? null : input, STDIN_FILENO) < 0 ||
            dup2(output < 0 ? null : output, STDOUT_FILENO) < 0 ||
            dup2(null, STDERR_FILENO) < 0)
            _exit(126);
        char *const environment[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL};
        execve(path, args, environment);
        _exit(127);
    }
    return wait_child(pid);
}

static int account_tool(const char *action, int input, int output)
{
    char *const args[] = {(char *)WEB_ACCOUNTS, (char *)action, NULL};
    return run_tool(WEB_ACCOUNTS, args, input, output);
}

static int published(char revision[WEB_TOKEN_SIZE + 1])
{
    int lock = publication_lock();
    if (lock < 0)
        return -1;
    int result = memfd_create("revival-web-published", MFD_CLOEXEC);
    char line[WEB_TOKEN_SIZE + 2];
    bool valid = result >= 0 && account_tool("--published", -1, result) == 0 &&
                 pread(result, line, sizeof(line), 0) == WEB_TOKEN_SIZE + 1 &&
                 line[WEB_TOKEN_SIZE] == '\n' && web_hex(line, WEB_TOKEN_SIZE);
    if (result >= 0)
        close(result);
    if (!valid) {
        close(lock);
        return -1;
    }
    if (revision) {
        memcpy(revision, line, WEB_TOKEN_SIZE);
        revision[WEB_TOKEN_SIZE] = 0;
    }
    return lock;
}

static bool managed_identity(const char *name, struct account_identity *identity)
{
    struct passwd account, *entry;
    struct group role, *group;
    char users[2048], groups[2048];
    if (getpwnam_r(name, &account, users, sizeof(users), &entry) || !entry ||
        entry->pw_uid < MIN_NATIVE_UID || entry->pw_uid > MAX_NATIVE_UID || entry->pw_gid != 65534 ||
        strcmp(entry->pw_shell, "/bin/false") ||
        getgrnam_r("revival-admin", &role, groups, sizeof(groups), &group) ||
        !group || group->gr_gid != 3100)
        return false;
    identity->uid = entry->pw_uid;
    identity->administrator = false;
    for (char **member = group->gr_mem; *member; ++member)
        if (!strcmp(name, *member)) {
            identity->administrator = true;
            break;
        }
    return true;
}

static bool shadow_active(const struct spwd *secret)
{
    time_t now = time(NULL);
    if (now < 0 || strncmp(secret->sp_pwdp, "$6$", 3) || secret->sp_lstchg == 0)
        return false;
    long today = (long)(now / 86400);
    return (secret->sp_expire < 0 || today < secret->sp_expire) &&
           (secret->sp_lstchg < 0 || (today >= secret->sp_lstchg &&
            (secret->sp_max < 0 || today - secret->sp_lstchg <= secret->sp_max)));
}

static bool verify_account(const char *name, const char *password, struct account_identity *identity)
{
    struct spwd password_entry, *secret;
    char shadow[2048];
    bool available = managed_identity(name, identity) &&
                     !getspnam_r(name, &password_entry, shadow, sizeof(shadow), &secret) &&
                     secret && shadow_active(secret);
    bool valid = available;
    if (password) {
        struct crypt_data data = {0};
        const char *expected = available ? secret->sp_pwdp : "$6$0123456789abcdef$";
        const char *computed = crypt_r(password, expected, &data);
        size_t length = strlen(expected);
        valid = available && computed && strlen(computed) == length &&
                CRYPTO_memcmp(computed, expected, length) == 0;
        explicit_bzero(&data, sizeof(data));
    }
    if (valid)
        valid = SHA256((const unsigned char *)secret->sp_pwdp, strlen(secret->sp_pwdp), identity->credential) != NULL;
    explicit_bzero(shadow, sizeof(shadow));
    return valid;
}

static bool same_identity(const struct account_identity *a, const struct account_identity *b)
{
    return a->uid == b->uid && a->administrator == b->administrator &&
           CRYPTO_memcmp(a->credential, b->credential, sizeof(a->credential)) == 0;
}

static struct session *lookup(const unsigned char token[WEB_TOKEN_SIZE], time_t now, bool *unavailable)
{
    *unavailable = false;
    if (now < 0 || !web_hex((const char *)token, WEB_TOKEN_SIZE))
        return NULL;
    for (size_t i = 0; i < WEB_SESSION_COUNT; ++i) {
        struct session *entry = &sessions[i];
        if (entry->until && (now >= entry->until || now >= entry->idle))
            explicit_bzero(entry, sizeof(*entry));
        if (!entry->until || CRYPTO_memcmp(entry->token, token, WEB_TOKEN_SIZE))
            continue;
        int lock = published(NULL);
        if (lock < 0) {
            *unavailable = true;
            return NULL;
        }
        struct account_identity identity;
        bool current = verify_account(entry->user, NULL, &identity) && same_identity(&identity, &entry->identity);
        close(lock);
        if (!current) {
            explicit_bzero(entry, sizeof(*entry));
            return NULL;
        }
        entry->idle = now + WEB_IDLE;
        return entry;
    }
    return NULL;
}

bool web_authorized(const unsigned char request[WEB_HEADER])
{
    bool unavailable;
    struct session *entry = lookup(request + 2, current_time(), &unavailable);
    return entry && entry->identity.administrator;
}

bool web_file_principal(const unsigned char request[WEB_HEADER], struct web_principal *principal)
{
    bool unavailable;
    struct session *entry = lookup(request + 2, current_time(), &unavailable);
    if (!entry)
        return false;
    memcpy(principal->name, entry->user, sizeof(principal->name));
    principal->uid = entry->identity.uid;
    principal->administrator = entry->identity.administrator;
    return true;
}

static struct session *create_session(const char *user, const struct account_identity *identity,
                                      bool default_password, time_t now)
{
    static const char digits[] = "0123456789abcdef";
    unsigned char entropy[WEB_TOKEN_SIZE / 2];
    if (getrandom(entropy, sizeof(entropy), GRND_NONBLOCK) != sizeof(entropy))
        return NULL;
    struct session *entry = &sessions[0];
    for (size_t i = 0; i < WEB_SESSION_COUNT; ++i)
        if (sessions[i].idle <= entry->idle)
            entry = &sessions[i];
    explicit_bzero(entry, sizeof(*entry));
    for (size_t i = 0; i < sizeof(entropy); ++i) {
        entry->token[i * 2] = digits[entropy[i] >> 4];
        entry->token[i * 2 + 1] = digits[entropy[i] & 15];
    }
    explicit_bzero(entropy, sizeof(entropy));
    entry->identity = *identity;
    memcpy(entry->user, user, strlen(user) + 1);
    entry->until = now + WEB_LIFETIME;
    entry->idle = now + WEB_IDLE;
    entry->default_password = default_password;
    return entry;
}

static bool active_account_name(const char *name)
{
    if (!name || name[0] < 'a' || name[0] > 'z' || strlen(name) > WEB_NAME_SIZE)
        return false;
    return strspn(name, "abcdefghijklmnopqrstuvwxyz0123456789_-") == strlen(name);
}

static bool printable(const char *value, size_t minimum)
{
    if (!value || strlen(value) < minimum || strlen(value) > WEB_SECRET_SIZE)
        return false;
    for (; *value; ++value)
        if ((unsigned char)*value < 32 || (unsigned char)*value > 126)
            return false;
    return true;
}

static unsigned char update_password(const char *user, const char *revision, const char *password)
{
    json_t *payload = json_pack("{s:s,s:s,s:s}", "revision", revision,
                                "name", user, "password", password);
    int input = memfd_create("revival-web-password", MFD_CLOEXEC);
    char *body = payload ? json_dumps(payload, JSON_COMPACT) : NULL;
    if (payload)
        json_decref(payload);
    int status = -1;
    if (input >= 0 && body && write(input, body, strlen(body)) == (ssize_t)strlen(body) &&
        lseek(input, 0, SEEK_SET) == 0)
        status = account_tool("account-password", input, -1);
    if (body) {
        explicit_bzero(body, strlen(body));
        free(body);
    }
    if (input >= 0)
        close(input);
    return status == 0 ? WEB_OK : status == 3 ? WEB_CONFLICT : WEB_UNAVAILABLE;
}

static void fill_session(struct web_reply *reply, const struct session *entry, bool mint)
{
    reply->result = WEB_OK;
    reply->default_password = entry->default_password;
    reply->administrator = entry->identity.administrator;
    memcpy(reply->user, entry->user, sizeof(reply->user));
    if (mint)
        memcpy(reply->token, entry->token, WEB_TOKEN_SIZE);
}

static void listener_request(int client, const unsigned char *request, size_t size)
{
    const unsigned char action = request[1];
    enum { BASE = WEB_HEADER + WEB_LISTENER_CONTEXT };
    const char path[] = "/usr/sbin/revival-web-listener";
    const char *operation = NULL, *first = NULL, *second = NULL, *third = NULL;
    char desired_port[WEB_LISTENER_PORT];
    unsigned char reply[WEB_MAX_BODY + 1] = {WEB_INVALID};
    json_t *body = NULL;
    ssize_t length = 0;
    int output = -1;

    if (size < BASE || size > BASE + WEB_MAX_BODY)
        goto done;
    if (!web_authorized(request)) {
        reply[0] = WEB_DENIED;
        goto done;
    }

    if (action == WEB_LISTENER_STATUS && size == BASE) {
        operation = "get";
    } else {
        body = json_loadb((const char *)request + BASE, size - BASE, JSON_REJECT_DUPLICATES, NULL);
        size_t count = json_object_size(body);
        if (action == WEB_LISTENER_TRIAL && count == 2) {
            json_t *port_value = json_object_get(body, "port");
            json_int_t port = json_integer_value(port_value);
            second = json_string_value(json_object_get(body, "bind"));
            if (port >= 1024 && port <= 65535 && second) {
                snprintf(desired_port, sizeof(desired_port), "%u", (unsigned int)port);
                first = desired_port;
                operation = "trial";
            }
        } else if ((action == WEB_LISTENER_CONFIRM || action == WEB_LISTENER_CANCEL) && count == 1) {
            first = json_string_value(json_object_get(body, "token"));
            if (first && strlen(first) == 32 && web_hex(first, 32)) {
                operation = "cancel";
                if (action == WEB_LISTENER_CONFIRM) {
                    operation = "confirm";
                    second = (const char *)request + WEB_HEADER;
                    third = second + WEB_LISTENER_ADDRESS;
                    if (!memchr(second, 0, WEB_LISTENER_ADDRESS) || !memchr(third, 0, WEB_LISTENER_PORT))
                        operation = NULL;
                }
            }
        }
    }
    if (!operation)
        goto done;

    output = memfd_create("revival-web-listener-reply", MFD_CLOEXEC);
    if (output < 0) {
        reply[0] = WEB_UNAVAILABLE;
        goto done;
    }
    char *const args[] = {(char *)path, (char *)operation, (char *)first, (char *)second, (char *)third, NULL};
    int status = run_tool(path, args, -1, output);
    length = pread(output, reply + 1, sizeof(reply) - 1, 0);
    if (length < 3 || length >= (ssize_t)sizeof(reply) - 1 || reply[length] != '\n' ||
        memchr(reply + 1, 0, (size_t)length)) {
        length = 0;
        status = -1;
    }
    reply[0] = status == 0 ? WEB_OK : status == 2 ? WEB_INVALID : status == 3 ? WEB_CONFLICT : WEB_UNAVAILABLE;
done:
    if (output >= 0)
        close(output);
    json_decref(body);
    (void)send(client, reply, 1 + (size_t)length, MSG_DONTWAIT | MSG_NOSIGNAL);
}

void web_session_request(int client, const unsigned char *request, size_t size)
{
    if (size >= WEB_HEADER && request[1] >= WEB_LISTENER_STATUS && request[1] <= WEB_LISTENER_CANCEL) {
        listener_request(client, request, size);
        return;
    }
    struct web_reply reply = {.result = WEB_INVALID};
    time_t now = current_time();
    if (size < WEB_HEADER || size > WEB_HEADER + WEB_MAX_BODY || now < 0)
        goto done;
    size_t length = size - WEB_HEADER;
    unsigned char action = request[1];
    bool unavailable = false;
    struct session *entry = action == WEB_LOGIN ? NULL : lookup(request + 2, now, &unavailable);
    if (unavailable) {
        reply.result = WEB_UNAVAILABLE;
        goto done;
    }
    if (!length && action == WEB_STATUS) {
        reply.result = WEB_OK;
        if (entry)
            fill_session(&reply, entry, false);
        goto done;
    }
    if (action != WEB_LOGIN && (!entry || (action == WEB_PASSWORD && !entry->identity.administrator))) {
        reply.result = WEB_DENIED;
        goto done;
    }
    json_t *body = json_loadb((const char *)request + WEB_HEADER, length, JSON_REJECT_DUPLICATES, NULL);
    if (!json_is_object(body))
        goto release;
    if (action == WEB_LOGOUT && !json_object_size(body)) {
        explicit_bzero(entry, sizeof(*entry));
        reply.result = WEB_OK;
    } else if ((action == WEB_LOGIN || action == WEB_PASSWORD) && json_object_size(body) == 2) {
        const char *first = json_string_value(json_object_get(body, action == WEB_LOGIN ? "username" : "current_password"));
        const char *second = json_string_value(json_object_get(body, action == WEB_LOGIN ? "password" : "new_password"));
        if (!printable(second, action == WEB_LOGIN ? 1 : 12) ||
            (action == WEB_LOGIN ? !active_account_name(first) : !printable(first, 1)))
            goto release;
        if (!login_attempts || now - login_window >= 60) {
            login_window = now;
            login_attempts = 0;
        }
        if (login_attempts >= WEB_LOGIN_LIMIT) {
            reply.result = WEB_LIMIT;
            goto release;
        }
        ++login_attempts;
        char revision[WEB_TOKEN_SIZE + 1];
        int lock = published(revision);
        if (lock < 0) {
            reply.result = WEB_UNAVAILABLE;
            goto release;
        }
        struct account_identity identity;
        bool valid = action == WEB_LOGIN ? verify_account(first, second, &identity) :
                     (verify_account(entry->user, first, &identity) && same_identity(&identity, &entry->identity));
        if (!valid) {
            close(lock);
            reply.result = WEB_DENIED;
        } else if (action == WEB_LOGIN) {
            struct session *fresh = create_session(first, &identity,
                !strcmp(first, "admin") && !strcmp(second, "admin"), now);
            close(lock);
            if (fresh)
                fill_session(&reply, fresh, true);
            else
                reply.result = WEB_UNAVAILABLE;
        } else {
            close(lock);
            reply.result = update_password(entry->user, revision, second);
            if (reply.result == WEB_OK)
                explicit_bzero(entry, sizeof(*entry));
        }
    }
release:
    json_decref(body);
done:
    (void)send(client, &reply, sizeof(reply), MSG_DONTWAIT | MSG_NOSIGNAL);
    explicit_bzero(&reply, sizeof(reply));
}
