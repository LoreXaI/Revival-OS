#define _GNU_SOURCE
#include "observer-exchange.h"
#include "../../full-system/storage-protection/admission.h"

#include <curl/curl.h>
#include <errno.h>
#include <jansson.h>
#include <regex.h>
#include <stdio.h>
#include <strings.h>
#include <sys/file.h>
#include <syslog.h>
#include <time.h>

#ifndef APPLICATION_ROOT
#define APPLICATION_ROOT "/run/revival-apps/amule/payload"
#endif
#define ASSET_PREFIX "assets/"
#define ASSET_REVISION_SIZE 64
#define AUTH_RUN "/run/revival-amule-gateway/"
#define UPSTREAM "http://127.0.0.1:14713/amule"
#define RESPONSE_LIMIT (2U * 1024U * 1024U)
#define REQUEST_LIMIT (16U * 1024U)
#define LOGIN_TIMEOUT_MS 18000L
#define API_TIMEOUT_MS 12000L
#define GATEWAY_TIMEOUT_MS 28000L
#define LOGIN_RETRY_SECONDS 4
#define SESSION_MAX_SECONDS 86400
#define TOKEN_LIMIT 512

struct bytes { char *data; size_t length; };

static int json_reply(long code, const char *body)
{
    printf("Status: %ld\r\nContent-Type: application/json; charset=utf-8\r\nCache-Control: no-store\r\n\r\n%s",
           code, body);
    return 0;
}

static int authorization_status(void)
{
    if (!native_web() || !browser_authorized())
        return 401;
    const unsigned char request[] = {ADMIN_VERSION, ADMIN_CAPABILITIES};
    unsigned char response;
    if (observer_exchange(request, sizeof(request), &response, 1, 5, true) != 1)
        return 503;
    return response == ADMIN_OK ? 200 : response == ADMIN_DENIED ? 401 : 503;
}

static bool same_origin(void)
{
    const char *host = variable("HTTP_HOST"), *origin = variable("HTTP_ORIGIN");
    return *host && !strncmp(origin, "https://", 8) && !strcmp(host, origin + 8) &&
           !strcmp(variable("HTTP_X_REVIVAL_ADMIN"), "1");
}

static const char *media_type(const char *path)
{
    const char *extension = strrchr(path, '.');
    const char *const types[][2] = {
        {".html", "text/html; charset=utf-8"}, {".css", "text/css; charset=utf-8"},
        {".js", "text/javascript; charset=utf-8"}, {".json", "application/json"},
        {".svg", "image/svg+xml"}, {".png", "image/png"}, {".webp", "image/webp"},
        {".ico", "image/x-icon"}, {".woff2", "font/woff2"},
    };
    for (size_t i = 0; extension && i < sizeof(types) / sizeof(*types); ++i)
        if (!strcmp(extension, types[i][0]))
            return types[i][1];
    return NULL;
}

static bool asset_revision(int directory, char revision[ASSET_REVISION_SIZE + 1])
{
    int fd = openat(directory, ".asset-revision", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return false;
    struct stat info;
    bool valid = fstat(fd, &info) == 0 && S_ISREG(info.st_mode) && info.st_uid == 0 &&
        !(info.st_mode & 0022) && info.st_nlink == 1 && info.st_size == ASSET_REVISION_SIZE + 1 &&
        read(fd, revision, ASSET_REVISION_SIZE + 1) == ASSET_REVISION_SIZE + 1 &&
        revision[ASSET_REVISION_SIZE] == '\n' && web_hex(revision, ASSET_REVISION_SIZE);
    close(fd);
    if (valid)
        revision[ASSET_REVISION_SIZE] = '\0';
    return valid;
}

static int asset(const char *relative)
{
    bool versioned = !strncmp(relative, ASSET_PREFIX, sizeof(ASSET_PREFIX) - 1);
    const char *requested = versioned ? relative + sizeof(ASSET_PREFIX) - 1 : NULL;
    if (versioned && (strlen(requested) <= ASSET_REVISION_SIZE + 1 ||
        requested[ASSET_REVISION_SIZE] != '/' || !web_hex(requested, ASSET_REVISION_SIZE)))
        return json_reply(404, "{\"error\":\"asset\"}");
    const char *path = versioned ? requested + ASSET_REVISION_SIZE + 1 : *relative ? relative : "index.html";
    const char *type = media_type(path);
    bool html = type && !strncmp(type, "text/html", sizeof("text/html") - 1);
    if (!type || (versioned && html) || (strcmp(path, "index.html") && strncmp(path, "js/", 3) && strncmp(path, "css/", 4) &&
                  strncmp(path, "i18n/", 5) && strncmp(path, "img/", 4) && strncmp(path, "fonts/", 6)))
        return json_reply(404, "{\"error\":\"asset\"}");
    int directory = open(APPLICATION_ROOT, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (directory < 0)
        return json_reply(503, "{\"error\":\"amule_asset_unavailable\"}");
    char revision[ASSET_REVISION_SIZE + 1];
    bool has_revision = !html && asset_revision(directory, revision);
    if (versioned && (!has_revision || memcmp(requested, revision, ASSET_REVISION_SIZE))) {
        close(directory);
        return json_reply(404, "{\"error\":\"amule_asset_revision\"}");
    }
    if (has_revision && !versioned) {
        close(directory);
        printf("Status: 302 Found\r\nLocation: /amule/" ASSET_PREFIX "%s/%s\r\nCache-Control: no-store\r\n"
               "Content-Length: 0\r\n\r\n", revision, path);
        return 0;
    }
    int web = openat(directory, "share/amuleapi-static", O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    close(directory);
    int fd = web < 0 ? -1 : openat(web, path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (web >= 0)
        close(web);
    struct stat info;
    if (fd < 0 || fstat(fd, &info) < 0 || !S_ISREG(info.st_mode) || info.st_uid ||
        (info.st_mode & 0022) || info.st_size < 1 || info.st_size > (off_t)RESPONSE_LIMIT) {
        if (fd >= 0)
            close(fd);
        return json_reply(503, "{\"error\":\"amule_asset_unavailable\"}");
    }
    printf("Status: 200 OK\r\nContent-Type: %s\r\nContent-Length: %lld\r\n", type, (long long)info.st_size);
    fputs(versioned ? "Cache-Control: private, max-age=31536000, immutable\r\nVary: Cookie\r\n\r\n" :
                     "Cache-Control: no-store\r\n\r\n", stdout);
    char buffer[8192];
    ssize_t count;
    while ((count = read(fd, buffer, sizeof(buffer))) > 0) {
        if (fwrite(buffer, 1, (size_t)count, stdout) != (size_t)count)
            break;
    }
    close(fd);
    return 0;
}

static bool path_valid(const char *path)
{
    for (const char *p = path; *p; ++p) {
        if (*p == '%' && !strncmp(p, "%3A", 3)) {
            p += 2;
        } else if (*p == '/') {
            if (p[1] == '/' || p[1] == '.')
                return false;
        } else if (!strchr("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.+:", *p)) {
            return false;
        }
    }
    return !strstr(path, "..");
}

static bool allowed(const char *method, const char *path)
{
    const char *pattern = NULL;
    const char *hash = "[0-9a-fA-F]{32}";
    char routes[640];
    if (!strcmp(method, "GET")) {
        snprintf(routes, sizeof(routes),
                 "^(status|downloads|clients(/[0-9]+)?|known_clients|shared|share_directories|servers|kad|categories(/[0-9]+)?|"
                 "stats/(tree|graphs/[a-z_]+)|logs/(amule|server_info)|search(/[0-9]+/results)?|"
                 "downloads/%s(/(comments|filenames|clients))?|shared/%s(/clients)?)$", hash, hash);
        pattern = routes;
    } else if (!strcmp(method, "POST")) {
        snprintf(routes, sizeof(routes),
                 "^(downloads|downloads_clear_completed|shared_reload|servers|servers/([0-9]+|by-address/[A-Za-z0-9.:%%-]+)/connect|"
                 "networks/(connect|disconnect)|kad/bootstrap|categories|search|search/[0-9]+/(stop|more)|search/results/%s/download)$", hash);
        pattern = routes;
    } else if (!strcmp(method, "PATCH")) {
        snprintf(routes, sizeof(routes),
                 "^((downloads|shared)(/%s)?|categories/[0-9]+|servers/([0-9]+|by-address/[A-Za-z0-9.:%%-]+))$",
                 hash);
        pattern = routes;
    } else if (!strcmp(method, "DELETE")) {
        snprintf(routes, sizeof(routes),
                 "^(downloads/%s|search/[0-9]+|categories/[0-9]+|servers/([0-9]+|by-address/[A-Za-z0-9.:%%-]+))$",
                 hash);
        pattern = routes;
    }
    regex_t compiled;
    if (!pattern || regcomp(&compiled, pattern, REG_EXTENDED | REG_NOSUB))
        return false;
    bool ok = regexec(&compiled, path, 0, NULL, 0) == 0;
    regfree(&compiled);
    return ok;
}

static bool file_links(json_t *body)
{
    json_t *links = json_object_get(body, "links");
    if (!json_is_array(links) || !json_array_size(links) || json_array_size(links) > 24)
        return false;
    size_t index;
    json_t *value;
    json_array_foreach(links, index, value) {
        const char *link = json_string_value(value);
        if (!link || strlen(link) != json_string_length(value) || strlen(link) > 4096 ||
            strncmp(link, "ed2k://|file|", 13))
            return false;
    }
    return true;
}

static bool download_cancellation(const char *method, const char *route)
{
    return !strcmp(method, "DELETE") && !strncmp(route, "downloads/", 10);
}

static bool partial_download_target(json_t *body)
{
    if (json_object_size(body) != 1)
        return false;
    json_t *target = json_object_get(body, "confirmed_target");
    if (json_object_size(target) != 4)
        return false;
    json_t *id = json_object_get(target, "ecid");
    if (!json_is_integer(id) || json_integer_value(id) <= 0 || json_integer_value(id) > UINT32_MAX)
        return false;
    const char *fields[] = {"name", "directory", "status"};
    for (size_t i = 0; i < sizeof(fields) / sizeof(fields[0]); ++i) {
        json_t *field = json_object_get(target, fields[i]);
        const char *value = json_string_value(field);
        if (!value || !*value || strlen(value) != json_string_length(field))
            return false;
    }
    /* A confirmed completed target selects permanent file deletion upstream. */
    const char *state = json_string_value(json_object_get(target, "status"));
    return !strcmp(state, "downloading") || !strcmp(state, "paused") || !strcmp(state, "stopped") ||
           !strcmp(state, "erroneous") || !strcmp(state, "insufficient_disk");
}

/* Only called for allowlisted routes. A result selected in the search
 * screen is also a new acquisition. Pause, stop and deletion stay usable. */
static bool starts_download(const char *method, const char *route, const char *body, size_t length)
{
    if (!strcmp(method,"POST"))
        return !strcmp(route,"downloads") || !strncmp(route,"search/results/",15);
    if (strcmp(method,"PATCH") || strncmp(route,"downloads",9) || !length)
        return false;
    json_auto_t *value = json_loadb(body, length, JSON_REJECT_DUPLICATES, NULL);
    json_t *action = json_object_get(value,"action");
    if (!value) return true;
    if (!action) return false;
    const char *name = json_string_value(action);
    return !name || (strcmp(name,"stop") && strcmp(name,"pause"));
}

static bool safe_body(const char *method, const char *route, const char *body, size_t length)
{
    bool link = !strcmp(method, "POST") && !strcmp(route, "downloads");
    bool category = (!strcmp(method, "POST") || !strcmp(method, "PATCH")) && !strncmp(route, "categories", 10);
    bool cancel = download_cancellation(method, route);
    if (!length)
        return !link && !category && !cancel;
    if (strcmp(variable("CONTENT_TYPE"), "application/json"))
        return false;
    json_auto_t *object = json_loadb(body, length, JSON_REJECT_DUPLICATES, NULL);
    if (!json_is_object(object))
        return false;
    if (link)
        return file_links(object);
    if (cancel)
        return partial_download_target(object);
    if (category) {
        /* Categories inherit the approved Incoming directory. */
        const char *key;
        json_t *value;
        json_object_foreach(object, key, value) {
            (void)value;
            if (strcmp(key, "name") && strcmp(key, "comment") && strcmp(key, "color") && strcmp(key, "priority"))
                return false;
        }
    }
    return true;
}

static size_t receive(char *chunk, size_t size, size_t count, void *opaque)
{
    struct bytes *buffer = opaque;
    size_t length = size * count;
    if (length > RESPONSE_LIMIT - buffer->length)
        return 0;
    char *expanded = realloc(buffer->data, buffer->length + length + 1);
    if (!expanded)
        return 0;
    buffer->data = expanded;
    memcpy(expanded + buffer->length, chunk, length);
    buffer->length += length;
    expanded[buffer->length] = '\0';
    return length;
}

static bool dedicated_listener(void)
{
    FILE *table = fopen("/proc/net/tcp", "re");
    if (!table)
        return false;
    char row[800], address[33], state[3];
    unsigned owner, hits = 0;
    bool dedicated = false;
    while (fgets(row, sizeof(row), table)) {
        if (sscanf(row, " %*u: %32s %*s %2s %*s %*s %*s %u", address, state, &owner) == 3 &&
            !strcmp(address, "0100007F:3979") && !strcmp(state, "0A")) {
            ++hits;
            dedicated = owner == 454;
        }
    }
    fclose(table);
    return hits == 1 && dedicated;
}

static int64_t monotonic_ms(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
        return -1;
    return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

/* One request per CGI process. Retain the original generation through
 * local authentication, including an eventual second API dispatch. */
static struct revival_ticket acquisition;
static int acquisition_required;
static long request(const char *route, const char *method, const char *input, size_t length,
                    const char *authorization, bool login, struct bytes *result, int64_t deadline)
{
    int64_t now = monotonic_ms();
    long limit = login ? LOGIN_TIMEOUT_MS : API_TIMEOUT_MS;
    if (now < 0 || deadline <= now)
        return 0;
    if (deadline - now < limit)
        limit = (long)(deadline - now);
    if (!dedicated_listener())
        return 0;
    char url[2048], header[600];
    int used = snprintf(url, sizeof(url), UPSTREAM "/%s", route);
    CURL *curl = used > 0 && (size_t)used < sizeof(url) ? curl_easy_init() : NULL;
    if (!curl)
        return 0;
    struct curl_slist *headers = curl_slist_append(NULL, "Content-Type: application/json");
    if (login) {
        headers = curl_slist_append(headers, "Accept: application/jwt");
    } else {
        snprintf(header, sizeof(header), "Authorization: Bearer %s", authorization);
        headers = curl_slist_append(headers, header);
    }
    curl_easy_setopt(curl, CURLOPT_URL, url);
    curl_easy_setopt(curl, CURLOPT_NOPROXY, "*");
    curl_easy_setopt(curl, CURLOPT_PROTOCOLS_STR, "http");
    curl_easy_setopt(curl, CURLOPT_CONNECTTIMEOUT_MS, 600L);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT_MS, limit);
    curl_easy_setopt(curl, CURLOPT_PATH_AS_IS, 1L);
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, headers);
    curl_easy_setopt(curl, CURLOPT_CUSTOMREQUEST, method);
    if (input) {
        curl_easy_setopt(curl, CURLOPT_POSTFIELDS, input);
        curl_easy_setopt(curl, CURLOPT_POSTFIELDSIZE, (long)length);
    }
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, receive);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, result);
    long status = 0;
    if (!login && acquisition_required && !revival_revalidate(&acquisition)) {
        curl_slist_free_all(headers);
        curl_easy_cleanup(curl);
        explicit_bzero(header, sizeof(header));
        return -409;
    }
    CURLcode outcome = curl_easy_perform(curl);
    if (outcome == CURLE_OK)
        curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &status);
    else {
        double duration = 0;
        curl_easy_getinfo(curl, CURLINFO_TOTAL_TIME, &duration);
        syslog(LOG_WARNING, "Revival aMule local API %s failed (curl=%d, %.2f seconds)",
               login ? "login" : "request", (int)outcome, duration);
    }
    curl_slist_free_all(headers);
    curl_easy_cleanup(curl);
    explicit_bzero(header, sizeof(header));
    return status;
}

static bool token_format(const char *token)
{
    const char allowed[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.";
    size_t length = strlen(token);
    return length >= 32 && length <= TOKEN_LIMIT && strspn(token, allowed) == length;
}

static bool login_token(char token[TOKEN_LIMIT + 1], json_int_t *expires, int64_t deadline)
{
    char password[65], body[90];
    int fd = open(AUTH_RUN "password", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    struct stat info;
    bool ok = fd >= 0 && fstat(fd, &info) == 0 && info.st_uid == 0 && S_ISREG(info.st_mode) &&
              (info.st_mode & 07777) == 0640 && info.st_nlink == 1 && info.st_size == 65 &&
              read(fd, password, sizeof(password)) == sizeof(password) && password[64] == '\n';
    if (fd >= 0)
        close(fd);
    password[64] = '\0';
    if (ok && web_hex(password, 64)) {
        int length = snprintf(body, sizeof(body), "{\"password\":\"%s\"}", password);
        struct bytes response = {0};
        long code = request("api/v1/auth/login?include_token=true", "POST", body, (size_t)length,
                            NULL, true, &response, deadline);
        json_auto_t *result = code == 200 ? json_loadb(response.data, response.length, JSON_REJECT_DUPLICATES, NULL) : NULL;
        const char *issued = json_string_value(json_object_get(result, "token"));
        const char *role = json_string_value(json_object_get(result, "role"));
        json_int_t now = (json_int_t)time(NULL);
        *expires = json_integer_value(json_object_get(result, "expires_at"));
        ok = issued && token_format(issued) && role && !strcmp(role, "admin") &&
             now > 0 && *expires > now && *expires - now <= SESSION_MAX_SECONDS;
        if (!ok && code)
            syslog(LOG_WARNING, "Revival aMule local API did not issue a usable session (HTTP %ld)", code);
        if (ok)
            strcpy(token, issued);
        if (response.data)
            explicit_bzero(response.data, response.length);
        free(response.data);
    } else {
        ok = false;
    }
    explicit_bzero(password, sizeof(password));
    explicit_bzero(body, sizeof(body));
    return ok;
}

static bool gateway_token(char token[TOKEN_LIMIT + 1], const char *rejected, int64_t deadline)
{
    int fd = open(AUTH_RUN "cache/token", O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
    struct stat info;
    if (fd < 0)
        return false;
    bool locked = false;
    for (int64_t now = monotonic_ms(); now >= 0 && now < deadline; now = monotonic_ms()) {
        if (flock(fd, LOCK_EX | LOCK_NB) == 0) {
            locked = true;
            break;
        }
        if (errno != EWOULDBLOCK && errno != EINTR)
            break;
        struct timespec delay = {.tv_nsec = 100000000};
        nanosleep(&delay, NULL);
    }
    bool ok = locked && fstat(fd, &info) == 0 &&
              S_ISREG(info.st_mode) && info.st_uid == geteuid() && info.st_nlink == 1 &&
              (info.st_mode & 07777) == 0600;
    if (ok) {
        char entry[TOKEN_LIMIT + 24];
        time_t now = time(NULL);
        ssize_t length = info.st_size < (off_t)sizeof(entry) && now >= info.st_mtime ?
                         read(fd, entry, sizeof(entry) - 1) : 0;
        entry[length > 0 ? length : 0] = '\0';
        char *end;
        errno = 0;
        json_int_t expires = strtoll(entry, &end, 10);
        ok = now > 0 && !errno && end != entry && *end == '\n' && expires > (json_int_t)now + 5 &&
             expires - (json_int_t)now <= SESSION_MAX_SECONDS && token_format(end + 1) &&
             (!rejected || strcmp(end + 1, rejected));
        if (ok)
            strcpy(token, end + 1);
        bool cooling_down = length == 1 && entry[0] == '!' && now - info.st_mtime < LOGIN_RETRY_SECONDS;
        if (!ok && !cooling_down) {
            ok = login_token(token, &expires, deadline);
            /* Concurrent callers share the result of a failed login briefly. */
            int size = ok ? snprintf(entry, sizeof(entry), "%lld\n%s", (long long)expires, token)
                          : snprintf(entry, sizeof(entry), "!");
            if (size <= 0 || (size_t)size >= sizeof(entry) || lseek(fd, 0, SEEK_SET) < 0 ||
                ftruncate(fd, 0) < 0 || write(fd, entry, (size_t)size) != size)
                ok = false;
        }
        explicit_bzero(entry, sizeof(entry));
    }
    close(fd);
    return ok;
}

static bool internal_auth_error(long code, const struct bytes *result)
{
    if (code == 401)
        return true;
    if (code != 429 || !result->data)
        return false;
    json_auto_t *body = json_loadb(result->data, result->length, JSON_REJECT_DUPLICATES, NULL);
    const char *reason = json_string_value(json_object_get(json_object_get(body, "error"), "code"));
    return reason && !strcmp(reason, "rate_limited");
}

static bool link_identity(const char *link, char hash[33], json_int_t *size)
{
    const char prefix[] = "ed2k://|file|";
    if (!link || strncmp(link, prefix, sizeof(prefix) - 1))
        return false;
    const char *name = link + sizeof(prefix) - 1, *separator = strchr(name, '|');
    if (!separator || separator == name)
        return false;
    const char *length = separator + 1;
    const size_t digits = strspn(length, "0123456789");
    if (!digits || digits > 18 || length[digits] != '|')
        return false;
    *size = strtoll(length, NULL, 10);
    const char *digest = length + digits + 1;
    if (*size <= 0 || strspn(digest, "0123456789abcdefABCDEF") != 32 || digest[32] != '|')
        return false;
    const char *end = digest + 33;
    if (!strncmp(end, "h=", 2)) {
        end += 2;
        if (strspn(end, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz234567") != 32 || end[32] != '|')
            return false;
        end += 33;
    }
    if (strcmp(end, "/"))
        return false;
    memcpy(hash, digest, 32);
    hash[32] = '\0';
    return true;
}

/* The native API groups invalid links and known files under one rejection.
 * A single read can confirm the latter. Never resend the add or infer an
 * invalid link when the read cannot confirm a matching shared file. */
static void describe_shared_link(const char *input, size_t length, struct bytes *result,
                                 const char *bearer, int64_t deadline)
{
    if (!result->data)
        return;
    json_auto_t *body = json_loadb(input, length, JSON_REJECT_DUPLICATES, NULL);
    json_auto_t *reply = json_loadb(result->data, result->length, JSON_REJECT_DUPLICATES, NULL);
    json_t *links = json_object_get(body, "links"), *entries = json_object_get(reply, "results");
    if (json_array_size(links) != 1 || json_array_size(entries) != 1)
        return;
    json_t *entry = json_array_get(entries, 0), *error = json_object_get(entry, "error");
    const char *reason = json_string_value(json_object_get(error, "code"));
    const char *identifier = json_string_value(json_object_get(entry, "id"));
    const char *link = json_string_value(json_array_get(links, 0));
    char hash[33];
    json_int_t size;
    if (!json_is_false(json_object_get(entry, "ok")) || !reason || strcmp(reason, "amuled_rejected") ||
        !identifier || !link || strcmp(identifier, link) || !link_identity(link, hash, &size))
        return;
    int64_t now = monotonic_ms();
    if (now < 0 || now >= deadline)
        return;
    if (deadline - now > 1500)
        deadline = now + 1500;
    char route[sizeof("api/v1/shared/") + 32];
    snprintf(route, sizeof(route), "api/v1/shared/%s", hash);
    struct bytes shared = {0};
    long status = request(route, "GET", NULL, 0, bearer, false, &shared, deadline);
    json_auto_t *file = status == 200 && shared.data ?
        json_loadb(shared.data, shared.length, JSON_REJECT_DUPLICATES, NULL) : NULL;
    free(shared.data);
    json_t *confirmed_hash = json_object_get(file, "hash");
    if (json_string_length(confirmed_hash) != 32 || strcasecmp(json_string_value(confirmed_hash), hash) ||
        json_integer_value(json_object_get(file, "size_bytes")) != size ||
        !json_is_false(json_object_get(file, "incomplete")) ||
        json_object_set_new(entry, "error", json_pack("{s:s,s:s}", "code", "already_shared",
                            "message", "The file is already shared.")))
        return;
    char *encoded = json_dumps(reply, JSON_COMPACT);
    if (encoded) {
        free(result->data);
        result->data = encoded;
        result->length = strlen(encoded);
    }
}

int main(void)
{
    int64_t started = monotonic_ms();
    int64_t deadline = started + GATEWAY_TIMEOUT_MS;
    int authentication = authorization_status();
    if (authentication == 401)
        return json_reply(401, "{\"error\":\"session\"}");
    if (authentication != 200)
        return json_reply(503, "{\"error\":\"admin_unavailable\"}");
    umask(077);
    const char *uri = variable("REQUEST_URI"), *method = variable("REQUEST_METHOD");
    size_t path_length = strcspn(uri, "?");
    if (path_length < 7 || path_length >= 384 || memcmp(uri, "/amule/", 7) || strlen(uri) >= 1600)
        return json_reply(404, "{\"error\":\"route\"}");
    char path[384];
    memcpy(path, uri + 7, path_length - 7);
    path[path_length - 7] = '\0';
    if (!path_valid(path))
        return json_reply(400, "{\"error\":\"path\"}");
    if (strncmp(path, "api/v1/", 7))
        return !strcmp(method, "GET") ? asset(path) : json_reply(405, "{\"error\":\"method\"}");
    const char *route = path + 7;
    if (!strcmp(route, "auth/session") && !strcmp(method, "GET"))
        return json_reply(200, "{\"role\":\"admin\",\"cancel_partial\":true}");
    if (!allowed(method, route))
        return json_reply(404, "{\"error\":\"route\"}");
    if (download_cancellation(method, route) && uri[path_length])
        return json_reply(400, "{\"error\":\"query\"}");
    bool post = strcmp(method, "GET") != 0;
    if (post && !same_origin())
        return json_reply(403, "{\"error\":\"origin\"}");
    const char *size = variable("CONTENT_LENGTH");
    if (strlen(size) > 5 || size[strspn(size, "0123456789")])
        return json_reply(400, "{\"error\":\"length\"}");
    size_t length = (size_t)strtoul(size, NULL, 10);
    char body[REQUEST_LIMIT + 1];
    if (length > REQUEST_LIMIT || (!post && length) ||
        (post && (fread(body, 1, length, stdin) != length || !safe_body(method, route, body, length))))
        return json_reply(400, "{\"error\":\"body\"}");
    acquisition_required = starts_download(method, route, body, length);
    if (acquisition_required && !revival_permit(&acquisition))
        return json_reply(409, "{\"error\":\"storage_protection_active\"}");
    for (const char *p = uri + path_length; *p; ++p)
        if ((unsigned char)*p <= 32 || (unsigned char)*p >= 127 || *p == '#')
            return json_reply(400, "{\"error\":\"query\"}");
    struct bytes result = {0};
    char bearer[TOKEN_LIMIT + 1];
    long code = 0;
    if (started >= 0 && gateway_token(bearer, NULL, deadline)) {
        code = request(uri + 7, method, post ? body : NULL, length, bearer, false, &result, deadline);
        if (code == 401) {
            free(result.data);
            result = (struct bytes){0};
            char rejected[sizeof(bearer)];
            strcpy(rejected, bearer);
            code = gateway_token(bearer, rejected, deadline) ?
                request(uri + 7, method, post ? body : NULL, length, bearer, false, &result, deadline) : 0;
            explicit_bzero(rejected, sizeof(rejected));
        }
    }
    if (code == 207 && !strcmp(method, "POST") && !strcmp(route, "downloads"))
        describe_shared_link(body, length, &result, bearer, deadline);
    explicit_bzero(bearer, sizeof(bearer));
    if (code == -409) {
        free(result.data);
        return json_reply(409, "{\"error\":\"storage_protection_active\"}");
    }
    if (code < 200 || code > 599 || internal_auth_error(code, &result)) {
        free(result.data);
        return json_reply(503, "{\"error\":\"amule_unavailable\"}");
    }
    printf("Status: %ld\r\nContent-Type: application/json; charset=utf-8\r\nCache-Control: no-store\r\n\r\n", code);
    if (result.length)
        fwrite(result.data, 1, result.length, stdout);
    free(result.data);
    return 0;
}
