#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <jansson.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef RUN
#define RUN "/run"
#endif
#ifndef STATE
#define STATE "/var/lib/revival-state"
#endif
#ifndef REQUIRE
#define REQUIRE "/usr/sbin/revival-state"
#endif
#ifndef DROPBEAR
#define DROPBEAR "/sbin/dropbear"
#endif
#ifndef SFTP_SERVER
#define SFTP_SERVER "/usr/libexec/sftp-server"
#endif
#ifndef SFTP_DATA
#define SFTP_DATA "/usr/sbin/revival-sftp-data"
#endif
#ifndef TRIAL_SECONDS
#define TRIAL_SECONDS 120
#endif
#ifndef CONTROL_UID
#define CONTROL_UID 0
#endif

#define RUNTIME RUN "/revival-remote-access"
#define POLICY STATE "/remote-ssh.json"
#define PENDING RUNTIME "/pending"
#define LISTENER RUNTIME "/listener"
#define TELNET_STOP RUNTIME "/telnet-stop"
#define TELNET_POLICY STATE "/remote-telnet"
#define TELNET_SECRET STATE "/remote-telnet.secret"
#define TELNET_BUS "/usr/libexec/revival/telnet/busybox"
#define TELNET_SESSION "/usr/libexec/revival/telnet-session"
#define MAIN_BUSYBOX "/bin/busybox"
#ifndef SOCKETS
#define SOCKETS "/proc/net/tcp"
#endif
#ifndef SOCKETS6
#define SOCKETS6 "/proc/net/tcp6"
#endif
#define INITIAL_REVISION "0000000000000000000000000000000000000000000000000000000000000000"

struct policy {
    bool enabled;
    int port;
    char revision[65];
};
struct preview {
    struct policy candidate;
    char address[16];
    char token[33];
    long long deadline;
};
struct listener {
    char address[16];
    int primary;
    int candidate;
    int supervisor;
    int telnet;
};
struct endpoint {
    pid_t process;
    int port;
};

static volatile sig_atomic_t stopping;
static int open_lock(const char *);

static int reply(json_t *result, int code)
{
    if (!result) return 4;
    int error = json_dumpf(result, stdout, JSON_COMPACT | JSON_ENSURE_ASCII);
    json_decref(result);
    return error == 0 && putchar('\n') != EOF ? code : 4;
}

static int error(int status, const char *code, const char *message)
{
    return reply(json_pack("{s:s,s:s}", "error", code, "message", message), status);
}

static long long now(void)
{
    struct timespec time;
    return clock_gettime(CLOCK_BOOTTIME, &time) == 0 ? time.tv_sec : -1;
}

static bool valid_ipv4(const char *address)
{
    struct in_addr ip;
    return address && inet_pton(AF_INET, address, &ip) == 1;
}

static bool valid_port(json_t *port)
{
    return json_is_integer(port) && json_integer_value(port) >= 1024 &&
           json_integer_value(port) <= 65535 && json_integer_value(port) != 8443;
}

static const char *hex_field(json_t *obj, const char *key, size_t length)
{
    json_t *field = json_object_get(obj, key);
    const char *value = json_string_value(field);
    if (!value || json_string_length(field) != length ||
        strspn(value, "0123456789abcdef") != length) return NULL;
    return value;
}

static bool random_hex(char *str, size_t length)
{
    unsigned char bytes[32];
    if (length > sizeof(bytes) || getrandom(bytes, length, 0) != (ssize_t)length) return false;
    for (size_t i = 0; i < length; ++i) snprintf(str + 2 * i, 3, "%02x", bytes[i]);
    return true;
}

static bool trusted_file(int fd, size_t max)
{
    struct stat st;
    return fd >= 0 && fstat(fd, &st) == 0 && S_ISREG(st.st_mode) &&
           st.st_uid == CONTROL_UID && st.st_gid == getegid() && st.st_nlink == 1 &&
           (st.st_mode & 07777) == 0600 && st.st_size >= 0 && (size_t)st.st_size <= max;
}

static int read_json(const char *path, json_t **value)
{
    int file = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (file < 0) return errno == ENOENT ? 0 : -1;
    char bytes[512];
    ssize_t length = trusted_file(file, sizeof(bytes) - 1) ? read(file, bytes, sizeof(bytes)) : -1;
    close(file);
    if (length <= 0 || length >= (ssize_t)sizeof(bytes)) return -1;
    *value = json_loadb(bytes, (size_t)length, JSON_REJECT_DUPLICATES, NULL);
    return *value ? 1 : -1;
}

static bool write_native(const char *dir, const char *path, const char *record, bool durable)
{
    char tmp[256];
    if (!record || snprintf(tmp, sizeof(tmp), "%s/.remote.XXXXXX", dir) >= (int)sizeof(tmp)) return false;
    int file = mkostemp(tmp, O_CLOEXEC);
    if (file < 0) return false;
    FILE *output = fdopen(file, "w");
    bool ok = output && fputs(record, output) >= 0 && fputc('\n', output) != EOF &&
              fflush(output) == 0 && (!durable || fsync(file) == 0);
    if (output) {
        if (fclose(output)) ok = false;
    } else {
        close(file);
    }
    if (ok) ok = rename(tmp, path) == 0;
    if (!ok) unlink(tmp);
    if (ok && durable) {
        int directory = open(dir, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        ok = directory >= 0 && fsync(directory) == 0;
        if (directory >= 0) close(directory);
    }
    return ok;
}

static bool write_json(const char *dir, const char *path, json_t *data, bool durable)
{
    char *record = data ? json_dumps(data, JSON_COMPACT | JSON_SORT_KEYS) : NULL;
    bool ok = write_native(dir, path, record, durable);
    free(record);
    return ok;
}

static bool telnet_supported(void)
{
    return access(TELNET_BUS, X_OK) == 0 && access(TELNET_SESSION, X_OK) == 0;
}

static bool telnet_has_secret(void)
{
    int fd = open(TELNET_SECRET, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    char hash[128];
    ssize_t size = trusted_file(fd, sizeof(hash) - 1) ? read(fd, hash, sizeof(hash)) : -1;
    if (fd >= 0) close(fd);
    return size == 107 && !strncmp(hash, "$6$", 3) && hash[19] == '$' && hash[size - 1] == '\n';
}

static bool telnet_policy(bool *enabled, int *port)
{
    *enabled = false;
    *port = 2323;
    int fd = open(TELNET_POLICY, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return errno == ENOENT;
    char record[17];
    ssize_t size = trusted_file(fd, sizeof(record) - 1) ? read(fd, record, sizeof(record)) : -1;
    close(fd);
    if (size <= 0 || size >= (ssize_t)sizeof(record)) return false;
    record[size] = 0;
    const char *digits;
    if (!strncmp(record, "true ", 5)) {
        *enabled = true;
        digits = record + 5;
    } else if (!strncmp(record, "false ", 6)) {
        digits = record + 6;
    } else return false;
    size_t count = strspn(digits, "0123456789");
    if (count < 4 || count > 5 || digits[0] == '0' || strcmp(digits + count, "\n")) return false;
    *port = atoi(digits);
    return *port >= 1024 && *port <= 65535;
}

static bool require_state(void)
{
    pid_t pid = fork();
    if (pid < 0) return false;
    if (pid == 0) {
        int sink = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (sink < 0 || dup2(sink, STDIN_FILENO) < 0 || dup2(sink, STDOUT_FILENO) < 0 ||
            dup2(sink, STDERR_FILENO) < 0) _exit(127);
        execl(REQUIRE, REQUIRE, "require", (char *)NULL);
        _exit(127);
    }
    int status;
    pid_t ended;
    do { ended = waitpid(pid, &status, 0); } while (ended < 0 && errno == EINTR);
    return ended == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0;
}

static bool fields(json_t *obj, struct policy *config)
{
    json_t *enabled = json_object_get(obj, "enabled");
    json_t *port = json_object_get(obj, "port");
    const char *revision = hex_field(obj, "revision", 64);
    if (!json_is_boolean(enabled) || !valid_port(port) || !revision) return false;
    config->enabled = json_is_true(enabled);
    config->port = (int)json_integer_value(port);
    strcpy(config->revision, revision);
    return true;
}

static bool load_policy(struct policy *config, bool ready)
{
    *config = (struct policy){.enabled = true, .port = 2222, .revision = INITIAL_REVISION};
    if (!ready) return true;
    json_auto_t *saved = NULL;
    int loaded = read_json(POLICY, &saved);
    return loaded == 0 || (loaded == 1 && json_object_size(saved) == 3 && fields(saved, config));
}

static int load_preview(struct preview *preview)
{
    json_auto_t *obj = NULL;
    int loaded = read_json(PENDING, &obj);
    if (loaded <= 0) return loaded;
    json_t *address = json_object_get(obj, "address");
    const char *token = hex_field(obj, "token", 32);
    json_t *deadline = json_object_get(obj, "deadline");
    if (json_object_size(obj) != 6 || !fields(obj, &preview->candidate) || !token ||
        !json_is_integer(deadline) || !valid_ipv4(json_string_value(address)) ||
        json_string_length(address) != strlen(json_string_value(address))) return -1;
    preview->deadline = (long long)json_integer_value(deadline);
    strcpy(preview->address, json_string_value(address));
    strcpy(preview->token, token);
    return 1;
}

static bool save_preview(const struct preview *preview)
{
    const struct policy *config = &preview->candidate;
    json_auto_t *obj = json_pack("{s:b,s:i,s:s,s:s,s:s,s:I}", "enabled", config->enabled,
                                "port", config->port, "revision", config->revision,
                                "address", preview->address, "token", preview->token,
                                "deadline", (json_int_t)preview->deadline);
    return write_json(RUNTIME, PENDING, obj, false);
}

static bool commit(struct policy *config)
{
    if (!random_hex(config->revision, 32)) return false;
    json_auto_t *obj = json_pack("{s:b,s:i,s:s}", "enabled", config->enabled, "port",
                                config->port, "revision", config->revision);
    return write_json(STATE, POLICY, obj, true);
}

static bool tcp_listens(const char *table, const char *endpoint)
{
    FILE *input = fopen(table, "re");
    if (!input) return false;
    char line[256], local[40], type[8];
    bool found = false;
    while (fgets(line, sizeof(line), input)) {
        if (sscanf(line, " %*d: %39s %*s %7s", local, type) == 2 &&
            !strcmp(local, endpoint) && !strcmp(type, "0A")) {
            found = true;
            break;
        }
    }
    fclose(input);
    return found;
}

static bool listen_seen(const char *address, int port)
{
    struct in_addr ip;
    if (port < 1 || port > 65535 || inet_pton(AF_INET, address, &ip) != 1) return false;
    char endpoint[16];
    snprintf(endpoint, sizeof(endpoint), "%08X:%04X", (unsigned int)ip.s_addr, (unsigned int)port);
    return tcp_listens(SOCKETS, endpoint);
}

static bool port_taken(const char *address, int port)
{
    if (listen_seen(address, port) || listen_seen("0.0.0.0", port)) return true;
    struct in_addr ip;
    if (inet_pton(AF_INET, address, &ip) != 1) return false;
    char endpoint[40];
    snprintf(endpoint, sizeof(endpoint), "0000000000000000FFFF0000%08X:%04X",
             (unsigned int)ip.s_addr, (unsigned int)port);
    if (tcp_listens(SOCKETS6, endpoint)) return true;
    snprintf(endpoint, sizeof(endpoint), "00000000000000000000000000000000:%04X", (unsigned int)port);
    return tcp_listens(SOCKETS6, endpoint);
}

static int data_port_reserved(int port)
{
    if (access(SFTP_DATA, X_OK) || access(STATE "/sftp-access.json", F_OK))
        return 0;
    char number[8];
    snprintf(number, sizeof(number), "%d", port);
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (!pid) {
        int sink = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (sink < 0 || dup2(sink, STDIN_FILENO) < 0 || dup2(sink, STDOUT_FILENO) < 0 ||
            dup2(sink, STDERR_FILENO) < 0) _exit(127);
        execl(SFTP_DATA, SFTP_DATA, "port-reserved", number, (char *)NULL);
        _exit(127);
    }
    int status;
    pid_t ended;
    do { ended = waitpid(pid, &status, 0); } while (ended < 0 && errno == EINTR);
    if (ended != pid || !WIFEXITED(status)) return -1;
    switch (WEXITSTATUS(status)) {
    case 0: return 1;
    case 1: return 0;
    default: return -1;
    }
}

static struct listener read_listener(void)
{
    struct listener result = {0};
    json_auto_t *doc = NULL;
    if (read_json(LISTENER, &doc) != 1) return result;
    const char *address = json_string_value(json_object_get(doc, "address"));
    json_t *primary = json_object_get(doc, "primary");
    json_t *candidate = json_object_get(doc, "candidate");
    json_t *pid = json_object_get(doc, "supervisor");
    if (!valid_ipv4(address) || !(valid_port(primary) || json_integer_value(primary) == 0) ||
        !(valid_port(candidate) || json_integer_value(candidate) == 0) ||
        !json_is_integer(pid) || json_integer_value(pid) <= 1 || json_integer_value(pid) > 2147483647)
        return result;
    result.supervisor = (int)json_integer_value(pid);
    if (kill(result.supervisor, 0) < 0) return (struct listener){0};
    strcpy(result.address, address);
    result.primary = (int)json_integer_value(primary);
    result.candidate = (int)json_integer_value(candidate);
    json_t *telnet = json_object_get(doc, "telnet");
    result.telnet = valid_port(telnet) ? (int)json_integer_value(telnet) : 0;
    return result;
}

static json_t *report(const struct policy *saved, const struct preview *preview)
{
    struct listener listener = read_listener();
    long long time = now();
    json_t *trial = preview ? json_pack("{s:b,s:i,s:s,s:I}", "enabled", preview->candidate.enabled,
                                       "port", preview->candidate.port, "token", preview->token,
                                       "seconds_left", (json_int_t)(preview->deadline > time ?
                                                                   preview->deadline - time : 0))
                             : json_null();
    if (!trial) return NULL;
    bool telnet_enabled = false;
    int telnet_port = 2323;
    if (require_state() && !telnet_policy(&telnet_enabled, &telnet_port)) telnet_enabled = false;
    bool telnet_available = telnet_supported();
    bool ssh_active = listen_seen(listener.address, listener.primary);
    struct stat sftp_server;
    bool sftp_available = stat(SFTP_SERVER, &sftp_server) == 0 && S_ISREG(sftp_server.st_mode) &&
                          access(SFTP_SERVER, X_OK) == 0;
    bool sftp_active = sftp_available && ssh_active;
    int sftp_trial_port = 0;
    if (sftp_available && preview && preview->candidate.enabled &&
        listener.candidate == preview->candidate.port && listen_seen(listener.address, listener.candidate))
        sftp_trial_port = listener.candidate;
    char hostname[256];
    if (gethostname(hostname, sizeof(hostname)) != 0) hostname[0] = 0;
    hostname[sizeof(hostname) - 1] = 0;
    if (hostname[strspn(hostname, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.-")])
        hostname[0] = 0;
    return json_pack("{s:s,s:{s:b,s:b,s:s,s:i,s:i,s:i,s:s},s:{s:b,s:b,s:b,s:s,s:s,s:i,s:i,s:i,s:s,s:b,s:b},"
                     "s:{s:b,s:b,s:b,s:s,s:i,s:b},s:o}",
                     "revision", saved->revision,
                     "ssh", "enabled", saved->enabled, "active", ssh_active, "address", listener.address,
                     "port", saved->port, "active_port", listener.primary, "recovery_port", 2222,
                     "authentication", "key",
                     "sftp", "supported", sftp_available, "enabled", sftp_available && saved->enabled,
                     "active", sftp_active, "address", sftp_active ? listener.address : "", "hostname", hostname,
                     "port", saved->port, "active_port", sftp_active ? listener.primary : 0,
                     "trial_active_port", sftp_trial_port,
                     "authentication", "key", "shared_ssh_listener", true, "isolated_accounts_supported", false,
                     "telnet", "supported", telnet_available, "enabled", telnet_enabled, "active",
                     listen_seen(listener.address, listener.telnet), "address", listener.address,
                     "port", telnet_port, "credential_configured", telnet_available && telnet_has_secret(),
                     "trial", trial);
}

static void interrupted(int signal_number)
{
    (void)signal_number;
    stopping = 1;
}

static bool endpoint_alive(struct endpoint *endpoint)
{
    if (!endpoint->process) return false;
    pid_t ended = waitpid(endpoint->process, NULL, WNOHANG);
    if (!ended || (ended < 0 && errno == EINTR)) return true;
    *endpoint = (struct endpoint){0};
    return false;
}

static void stop_endpoint(struct endpoint *endpoint)
{
    if (!endpoint_alive(endpoint)) return;
    if (kill(endpoint->process, SIGTERM) == 0) {
        /* Wait only on the original direct child, never a PID recovered from disk. */
        do {} while (waitpid(endpoint->process, NULL, 0) < 0 && errno == EINTR);
    }
    *endpoint = (struct endpoint){0};
}

static struct endpoint start_endpoint(const char *address, int port)
{
    char binding[24], pidfile[128];
    snprintf(binding, sizeof(binding), "%s:%d", address, port);
    pid_t pid = fork();
    if (pid == 0) {
        snprintf(pidfile, sizeof(pidfile), RUNTIME "/dropbear.%ld.pid", (long)getpid());
        char *const args[] = {DROPBEAR, "-F", "-s", "-j", "-k", "-p", binding,
                              "-r", "/etc/dropbear/host_key", "-P", pidfile, NULL};
        execv(args[0], args);
        _exit(127);
    }
    return pid > 0 ? (struct endpoint){.process = pid, .port = port} : (struct endpoint){0};
}

static struct endpoint start_telnet(const char *address, int port)
{
    char service[8];
    snprintf(service, sizeof(service), "%d", port);
    pid_t pid = fork();
    if (pid == 0) {
        execl(TELNET_BUS, "busybox", "tcpsvd", "-c", "4", "-C", "1", address, service,
              TELNET_SESSION, "connection", (char *)NULL);
        _exit(127);
    }
    return pid > 0 ? (struct endpoint){.process = pid, .port = port} : (struct endpoint){0};
}

static int permitted_telnet(const char *address, const struct policy *ssh)
{
    struct in_addr ip;
    if (!telnet_supported() || access(TELNET_STOP, F_OK) == 0 ||
        inet_pton(AF_INET, address, &ip) != 1) return 0;
    unsigned int number = ntohl(ip.s_addr);
    if (number >> 24 != 10 && number >> 20 != 0xac1 && number >> 16 != 0xc0a8) return 0;
    bool enabled;
    int port;
    return telnet_policy(&enabled, &port) && enabled && telnet_has_secret() &&
           (!ssh->enabled || ssh->port != port) && port != 2222 && port != 8443 ? port : 0;
}

static void supervise(const char *address)
{
    struct sigaction handler = {.sa_handler = interrupted};
    sigemptyset(&handler.sa_mask);
    sigaction(SIGTERM, &handler, NULL);
    sigaction(SIGINT, &handler, NULL);
    sigaction(SIGHUP, &handler, NULL);

    struct endpoint primary = {0}, secondary = {0}, telnet = {0};
    struct policy saved;
    /* Keep the last trusted policy in memory if state is unmounted for ordinary shutdown. */
    bool verified_state = require_state();
    if (!load_policy(&saved, verified_state))
        saved = (struct policy){.enabled = true, .port = 2222, .revision = INITIAL_REVISION};
    struct stat state_status;
    bool have_stamp = verified_state && stat(POLICY, &state_status) == 0;
    int previous_primary = -1, previous_secondary = -1, previous_telnet = -1;
    long long retry_at = 0, retry_telnet = 0;
    char last_revision[65] = "";
    bool fallback = false;
    while (!stopping) {
        struct stat change;
        bool found = stat(POLICY, &change) == 0;
        if ((found != have_stamp || (found && (change.st_ino != state_status.st_ino ||
             change.st_dev != state_status.st_dev || change.st_mtim.tv_sec != state_status.st_mtim.tv_sec ||
             change.st_mtim.tv_nsec != state_status.st_mtim.tv_nsec))) && require_state()) {
            struct policy updated;
            if (load_policy(&updated, true)) {
                saved = updated;
                have_stamp = found;
                if (found) state_status = change;
                verified_state = true;
            }
        }
        endpoint_alive(&primary);
        endpoint_alive(&secondary);
        struct preview preview = {0};
        long long time = now();
        int preview_state = load_preview(&preview);
        if (preview_state == 1 && time >= preview.deadline) {
            int lock = open_lock(RUNTIME "/lock");
            if (lock >= 0) {
                if (load_preview(&preview) == 1 && time >= preview.deadline) unlink(PENDING);
                close(lock);
            }
        }
        bool fresh_preview = preview_state == 1 && time >= 0 &&
                             time < preview.deadline && !strcmp(address, preview.address);
        /* With no policy file, a late mount does not change its stat fingerprint. */
        if (fresh_preview && !verified_state && require_state()) {
            struct policy updated;
            if (load_policy(&updated, true)) {
                saved = updated;
                verified_state = true;
                /* A slow probe may outlive the request that published the preview. */
                continue;
            }
        }
        bool pending = fresh_preview && verified_state &&
                       !strcmp(saved.revision, preview.candidate.revision);
        if (strcmp(last_revision, saved.revision)) {
            strcpy(last_revision, saved.revision);
            retry_at = 0;
            fallback = false;
        }
        if (saved.enabled && saved.port != 2222 && !primary.process && retry_at > time) fallback = true;
        int desired = saved.enabled ? (fallback ? 2222 : saved.port) : 0;
        int alternative = pending && preview.candidate.enabled ? preview.candidate.port : 0;
        if (primary.port != desired) {
            stop_endpoint(&primary);
            if (desired && secondary.port == desired) {
                primary = secondary;
                secondary = (struct endpoint){0};
            } else if (desired && (time >= retry_at || (fallback && retry_at - time > 1))) {
                primary = start_endpoint(address, desired);
                retry_at = time + 5;
            }
        }
        if (secondary.port != alternative || (alternative && alternative == desired)) {
            stop_endpoint(&secondary);
            if (alternative && alternative != desired)
                secondary = start_endpoint(address, alternative);
        }
        endpoint_alive(&telnet);
        int telnet_port = verified_state ? permitted_telnet(address, &saved) : 0;
        if (telnet.port != telnet_port) {
            stop_endpoint(&telnet);
            if (telnet_port && time >= retry_telnet) {
                telnet = start_telnet(address, telnet_port);
                retry_telnet = time + 5;
            }
        }
        int active_telnet = endpoint_alive(&telnet) && listen_seen(address, telnet.port) ? telnet.port : 0;
        int active = endpoint_alive(&primary) && listen_seen(address, primary.port) ? primary.port : 0;
        int candidate = endpoint_alive(&secondary) && listen_seen(address, secondary.port) ? secondary.port : 0;
        if (active != previous_primary || candidate != previous_secondary || active_telnet != previous_telnet) {
            json_auto_t *doc = json_pack("{s:s,s:i,s:i,s:i,s:i}", "address", address, "primary", active,
                                         "candidate", candidate, "supervisor", (int)getpid(), "telnet", active_telnet);
            if (write_json(RUNTIME, LISTENER, doc, false)) {
                previous_primary = active;
                previous_secondary = candidate;
                previous_telnet = active_telnet;
            }
        }
        struct timespec delay = {.tv_sec = 1};
        nanosleep(&delay, NULL);
    }
    stop_endpoint(&secondary);
    stop_endpoint(&primary);
    stop_endpoint(&telnet);
    unlink(LISTENER);
}

static bool wait_candidate(const struct preview *preview)
{
    for (int i = 0; i < 12; ++i) {
        struct listener listener = read_listener();
        if (!strcmp(listener.address, preview->address) &&
            listener.candidate == preview->candidate.port &&
            listen_seen(listener.address, listener.candidate)) return true;
        struct timespec delay = {.tv_nsec = 250000000};
        nanosleep(&delay, NULL);
    }
    return false;
}

static bool private_runtime(void)
{
    if (mkdir(RUNTIME, 0700) < 0 && errno != EEXIST) return false;
    struct stat s;
    return lstat(RUNTIME, &s) == 0 && S_ISDIR(s.st_mode) && s.st_uid == CONTROL_UID &&
           s.st_gid == getegid() && (s.st_mode & 07777) == 0700;
}

static int open_lock(const char *path)
{
    int fd = open(path, O_RDWR | O_CREAT | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC, 0600);
    if (!trusted_file(fd, 0) || flock(fd, LOCK_EX | LOCK_NB) < 0) {
        if (fd >= 0) close(fd);
        return -1;
    }
    return fd;
}

static json_t *body(bool allow_empty)
{
    char buffer[512];
    size_t size = fread(buffer, 1, sizeof(buffer), stdin);
    if (ferror(stdin) || size >= sizeof(buffer)) return NULL;
    return !size && allow_empty ? json_object() :
           json_loadb(buffer, size, JSON_REJECT_DUPLICATES, NULL);
}

static bool stdout_policy(const struct policy *saved)
{
    return printf("%s %d\n", saved->enabled ? "on" : "off", saved->port) > 0;
}

static bool valid_password(const json_t *password)
{
    const unsigned char *value = (const unsigned char *)json_string_value(password);
    size_t length = json_string_length(password);
    if (!value || length < 12 || length > 72) return false;
    for (size_t i = 0; i < length; ++i)
        if (value[i] < 32 || value[i] > 126) return false;
    return true;
}

static bool save_telnet_secret(json_t *password)
{
    char *value = (char *)json_string_value(password);
    size_t length = json_string_length(password);
    char salt[17];
    int input[2], output[2];
    if (!random_hex(salt, 8) || pipe2(input, O_CLOEXEC) != 0) return false;
    if (pipe2(output, O_CLOEXEC) != 0) {
        close(input[0]);
        close(input[1]);
        return false;
    }
    pid_t pid = fork();
    if (pid == 0) {
        if (dup2(input[0], STDIN_FILENO) < 0 || dup2(output[1], STDOUT_FILENO) < 0) _exit(127);
        execl(MAIN_BUSYBOX, "busybox", "mkpasswd", "-m", "sha512", "-S", salt, "-P", "0", (char *)NULL);
        _exit(127);
    }
    close(input[0]);
    close(output[1]);
    signal(SIGPIPE, SIG_IGN);
    bool sent = pid > 0 && write(input[1], value, length) == (ssize_t)length &&
                write(input[1], "\n", 1) == 1;
    explicit_bzero(value, length);
    close(input[1]);
    char hash[128];
    size_t read_total = 0;
    while (read_total < sizeof(hash)) {
        ssize_t got = read(output[0], hash + read_total, sizeof(hash) - read_total);
        if (got < 0 && errno == EINTR) continue;
        if (got <= 0) break;
        read_total += (size_t)got;
    }
    close(output[0]);
    int status;
    pid_t ended;
    do { ended = pid > 0 ? waitpid(pid, &status, 0) : -1; } while (pid > 0 && ended < 0 && errno == EINTR);
    bool valid = sent && ended == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0 &&
                 read_total == 107 && !memcmp(hash, "$6$", 3) &&
                 !memcmp(hash + 3, salt, 16) && hash[19] == '$' && hash[106] == '\n';
    if (valid) {
        hash[106] = 0;
        valid = write_native(STATE, TELNET_SECRET, hash, true);
    }
    explicit_bzero(hash, sizeof(hash));
    return valid;
}

static bool stop_telnet(void)
{
    if (!telnet_supported()) return true;
    if (!write_native(RUNTIME, TELNET_STOP, "stop", false)) return false;
    for (int attempt = 0; attempt < 12; ++attempt) {
        struct listener listener = read_listener();
        if (!listener.telnet || !listen_seen(listener.address, listener.telnet)) return true;
        struct timespec delay = {.tv_nsec = 250000000};
        nanosleep(&delay, NULL);
    }
    return false;
}

static int configure_telnet(const char *setting, const char *number, const struct policy *ssh)
{
    size_t digits = strlen(number);
    if ((strcmp(setting, "true") && strcmp(setting, "false")) ||
        digits < 4 || digits > 5 || number[0] == '0' || strspn(number, "0123456789") != digits)
        return 2;
    int port = atoi(number);
    if (port < 1024 || port > 65535 || port == 2222 || port == 8443 ||
        (ssh->enabled && port == ssh->port)) return 2;
    if (!strcmp(setting, "true") && (!telnet_supported() || !telnet_has_secret())) {
        fputs("Provision the dedicated lab Telnet credential first.\n", stderr);
        return 1;
    }
    struct listener listener = read_listener();
    if (!strcmp(setting, "true") && listener.telnet != port &&
        port_taken(listener.address, port)) return 2;
    char record[20];
    snprintf(record, sizeof(record), "%s %d", setting, port);
    return write_native(STATE, TELNET_POLICY, record, true) ? 0 : 1;
}

int main(int argc, char **argv)
{
    umask(077);
    if (geteuid() != CONTROL_UID || !private_runtime())
        return error(4, "unavailable", "Accesso remoto non disponibile.");
    const char *action = argc >= 2 ? argv[1] : "";
    if (argc == 3 && !strcmp(action, "supervise") && valid_ipv4(argv[2])) {
        if (open_lock(RUNTIME "/supervisor.lock") < 0) return 1;
        supervise(argv[2]);
        return 0;
    }

    if (argc == 2 && !strcmp(action, "telnet-stop")) return stop_telnet() ? 0 : 1;
    bool telnet_config = argc == 4 && !strcmp(action, "telnet-configure");
    bool confirm = !strcmp(action, "confirm");
    bool from_ssh = confirm && argc == 4 && !strcmp(argv[2], "from-ssh");
    if (argc != 2 && !from_ssh && !telnet_config) return error(2, "action", "Azione di accesso remoto non valida.");
    bool ready = require_state();
    struct policy saved;
    if (!load_policy(&saved, ready)) return error(4, "policy", "Politica SSH non leggibile.");
    if (!strcmp(action, "ssh-policy")) return stdout_policy(&saved) ? 0 : 4;
    struct preview preview = {0};
    int pending = load_preview(&preview);
    if (pending < 0) return error(4, "policy", "Prova SSH non leggibile.");
    long long time = now();
    if (time < 0) return error(4, "timer", "Timer per la prova SSH non disponibile.");
    bool running = pending && time < preview.deadline && !strcmp(preview.candidate.revision, saved.revision);
    if (!strcmp(action, "status")) return reply(report(&saved, running ? &preview : NULL), 0);
    if (!ready) return error(4, "state", "Le impostazioni richiedono lo stato persistente verificato.");
    if (open_lock(RUN "/revival-management-transition.lock") < 0 ||
        open_lock(RUNTIME "/lock") < 0)
        return error(3, "busy", "È in corso un'altra modifica amministrativa.");
    /* Re-read under the request lock, including after the lifetime of a competing invocation. */
    if (!load_policy(&saved, ready) || (pending = load_preview(&preview)) < 0)
        return error(4, "policy", "Politica SSH non leggibile.");
    time = now();
    running = pending && time >= 0 && time < preview.deadline &&
              !strcmp(preview.candidate.revision, saved.revision);
    if (!running && pending && unlink(PENDING)) return error(4, "rollback", "Prova precedente non rimossa.");
    if (telnet_config) {
        if (running) return 1;
        return configure_telnet(argv[2], argv[3], &saved);
    }

    json_auto_t *request = body(from_ssh);
    if (!json_is_object(request)) return error(2, "invalid-request", "Richiesta SSH non valida.");
    if (!strcmp(action, "trial")) {
        struct policy candidate;
        if (json_object_size(request) != 3 || !fields(request, &candidate))
            return error(2, "configuration", "La porta SSH deve essere tra 1024 e 65535. La 8443 è riservata al pannello.");
        if (running || access(RUN "/revival-network-edit/pending", F_OK) == 0 ||
            access(RUN "/revival-network-edit/address", F_OK) == 0 ||
            strcmp(candidate.revision, saved.revision))
            return error(3, "pending", "È già attiva una prova o la revisione non è più corrente.");
        if (candidate.enabled == saved.enabled && (!candidate.enabled || candidate.port == saved.port))
            return error(2, "configuration", "La configurazione SSH è già impostata così.");
        struct listener listener = read_listener();
        if (!listener.supervisor ||
            (saved.enabled && listener.primary != 2222 && listener.primary != saved.port))
            return error(4, "supervisor", "Supervisore SSH della LAN non pronto.");
        if (candidate.enabled) {
            int reserved = data_port_reserved(candidate.port);
            if (reserved > 0) return error(3, "port", "La porta è riservata al servizio SFTP dati.");
            if (reserved < 0) return error(4, "port", "La porta configurata per SFTP dati non è verificabile.");
            if (port_taken(listener.address, candidate.port))
                return error(3, "port", "La porta candidata è già in uso.");
        }
        preview = (struct preview){.candidate = candidate, .deadline = time + TRIAL_SECONDS};
        strcpy(preview.address, listener.address);
        if (!random_hex(preview.token, 16) || !save_preview(&preview))
            return error(4, "timer", "Impossibile registrare la prova SSH.");
        if (candidate.enabled && !wait_candidate(&preview)) {
            unlink(PENDING);
            return error(4, "listener", "Il listener SSH di prova non è partito. Impostazioni precedenti conservate.");
        }
        return reply(report(&saved, &preview), 0);
    }

    if (!strcmp(action, "telnet-password")) {
        if (!telnet_supported()) return error(4, "unavailable", "Profilo Telnet assente.");
        const char *revision = hex_field(request, "revision", 64);
        json_t *password = json_object_get(request, "password");
        if (json_object_size(request) != 2 || !revision || !valid_password(password))
            return error(2, "password", "Usare da 12 a 72 caratteri ASCII stampabili.");
        if (strcmp(revision, saved.revision))
            return error(3, "revision", "La pagina Accesso remoto non è più aggiornata.");
        if (!save_telnet_secret(password))
            return error(4, "write", "Impossibile aggiornare la credenziale dedicata.");
        return reply(report(&saved, running ? &preview : NULL), 0);
    }
    if (!confirm && strcmp(action, "cancel"))
        return error(2, "action", "Azione di accesso remoto non valida.");
    if (!running) return error(3, "expired", "Prova SSH scaduta o cambiata.");
    const char *token = hex_field(request, "token", 32);
    if (!(from_ssh && json_object_size(request) == 0) &&
        (json_object_size(request) != 1 || !token || strcmp(token, preview.token)))
        return error(2, "token", "Codice della prova SSH non valido.");
    if (confirm) {
        struct listener listener = read_listener();
        char port[8];
        snprintf(port, sizeof(port), "%d", preview.candidate.port);
        if (strcmp(listener.address, preview.address) ||
            (preview.candidate.enabled && (!from_ssh || strcmp(argv[3], port) ||
             listener.candidate != preview.candidate.port || !listen_seen(listener.address, listener.candidate))) ||
            (!preview.candidate.enabled && from_ssh))
            return error(3, "destination", preview.candidate.enabled ?
                         "Confermare dalla sessione SSH aperta sulla nuova porta con la chiave del proprietario." :
                         "Confermare la disabilitazione dal pannello HTTPS.");
        if (!commit(&preview.candidate))
            return error(4, "write", "Configurazione permanente non sincronizzata.");
        saved = preview.candidate;
    }
    if (unlink(PENDING)) return error(4, "rollback", "Impossibile chiudere la prova SSH.");
    return reply(report(&saved, NULL), 0);
}
