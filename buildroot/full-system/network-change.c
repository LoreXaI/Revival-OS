#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <jansson.h>
#include <openssl/pem.h>
#include <openssl/sha.h>
#include <openssl/x509v3.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef STATE
#define STATE "/var/lib/revival-state"
#endif
#ifndef RUN
#define RUN "/run"
#endif
#ifndef NATIVE
#define NATIVE "/usr/libexec/revival/network-native"
#endif
#ifndef CONTROL
#define CONTROL "/usr/libexec/revival/network-change"
#endif
#ifndef REQUIRE
#define REQUIRE "/usr/sbin/revival-state"
#endif
#ifndef TRIAL_SECONDS
#define TRIAL_SECONDS 120
#endif

#define EDIT RUN "/revival-network-edit"
#define TRIAL EDIT "/pending"
#define SAVED STATE "/network-static"
#define FALLBACK RUN "/revival-network-static-failed"
#define CERT STATE "/observer/server.crt"
#define TOKEN_SIZE 32

struct config {
    char device[5];
    char address[16];
    int prefix;
    char gateway[16];
    char dns[16];
};

struct current {
    struct config config;
    char mode[12];
};

struct trial {
    struct config config;
    struct current incumbent;
    char token[TOKEN_SIZE + 1];
    char saved_hash[65];
    long long deadline;
    unsigned web_port;
};

static char *const clean_env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL};

static void failure(int code, const char *error, const char *message)
{
    json_auto_t *reply = json_pack("{s:s,s:s}", "error", error, "message", message);
    if (reply) json_dumpf(reply, stdout, JSON_COMPACT | JSON_ENSURE_ASCII);
    puts("");
    exit(code);
}

static int run(char *const args[], char *output, size_t length)
{
    int fd = memfd_create("revival-network-native", MFD_CLOEXEC);
    if (fd < 0) return -1;
    pid_t pid = fork();
    if (!pid) {
        int devnull = open("/dev/null", O_RDONLY);
        if (devnull < 0 || dup2(devnull, STDIN_FILENO) < 0 || dup2(fd, STDOUT_FILENO) < 0 ||
            dup2(fd, STDERR_FILENO) < 0) _exit(127);
        if (devnull != STDIN_FILENO) close(devnull);
        execve(args[0], args, clean_env);
        _exit(127);
    }
    int status;
    pid_t ended;
    do { ended = pid > 0 ? waitpid(pid, &status, 0) : -1; } while (pid > 0 && ended < 0 && errno == EINTR);
    bool ok = ended > 0 && WIFEXITED(status) && WEXITSTATUS(status) == 0;
    if (ok && output && length) {
        ssize_t got = lseek(fd, 0, SEEK_SET) < 0 ? -1 : read(fd, output, length);
        ok = got >= 0 && (size_t)got < length;
        if (ok) output[got] = 0;
    }
    close(fd);
    return ok ? 0 : -1;
}

static int native(const char *operation, const struct config *config, char *out, size_t size)
{
    char prefix[12];
    if (config) snprintf(prefix, sizeof(prefix), "%d", config->prefix);
    char *const args[] = {NATIVE, (char *)operation, config ? (char *)config->device : NULL,
                         config ? (char *)config->address : NULL, config ? prefix : NULL, NULL};
    return run(args, out, size);
}

static int native_web(const char *operation, const struct config *config, const char *incumbent, unsigned port)
{
    char prefix[12], service[12];
    snprintf(service, sizeof(service), "%u", port);
    if (config) snprintf(prefix, sizeof(prefix), "%d", config->prefix);
    char *const args[] = {NATIVE, (char *)operation,
        config ? (char *)config->device : (char *)incumbent,
        config ? (char *)config->address : service,
        config ? prefix : NULL,
        config ? (char *)incumbent : NULL,
        config ? service : NULL, NULL};
    return run(args, NULL, 0);
}

static unsigned parse_port(const char *text)
{
    size_t length = strlen(text);
    if (!length || length > 5 || *text == '0' || strspn(text, "0123456789") != length) return 0;
    unsigned number = 0;
    while (*text) number = number * 10 + (unsigned)(*text++ - '0');
    return number >= 1024 && number <= 65535 ? number : 0;
}

static long long monotonic_seconds(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_BOOTTIME, &ts) != 0) return -1;
    return ts.tv_sec;
}

static bool parse_ipv4(const char *text, uint32_t *number)
{
    struct in_addr ip;
    if (!text || inet_pton(AF_INET, text, &ip) != 1) return false;
    *number = ntohl(ip.s_addr);
    return true;
}

static bool is_private(uint32_t ip)
{
    return ip >> 24 == 10 || ip >> 20 == 0xac1 || ip >> 16 == 0xc0a8;
}

static bool is_host(uint32_t ip, uint32_t mask)
{
    return (ip & ~mask) != 0 && (ip & ~mask) != ~mask;
}

static bool valid_config(const struct config *config)
{
    if (strcmp(config->device, "eth0") && strcmp(config->device, "eth1")) return false;
    if (config->prefix < 8 || config->prefix > 30) return false;
    uint32_t mask = UINT32_MAX << (32 - config->prefix);
    uint32_t ip, gateway, dns;
    if (!parse_ipv4(config->address, &ip) || !is_private(ip) || !is_host(ip, mask)) return false;
    if (*config->gateway && (!parse_ipv4(config->gateway, &gateway) || gateway == ip ||
        (gateway & mask) != (ip & mask) || !is_host(gateway, mask))) return false;
    return !*config->dns || (parse_ipv4(config->dns, &dns) && dns >> 24 > 0 && dns >> 24 != 127 &&
                             dns >> 24 < 224 && dns >> 16 != 0xa9fe);
}

static bool cert_matches(const char *address)
{
    int fd = open(CERT, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return false;
    struct stat details;
    if (fstat(fd, &details) != 0 || !S_ISREG(details.st_mode) ||
        details.st_uid != 0 || details.st_gid != 0 || (details.st_mode & 07777) != 0600 ||
        details.st_nlink != 1 || details.st_size <= 0 || details.st_size > 65536) {
        close(fd);
        return false;
    }
    FILE *input = fdopen(fd, "r");
    if (!input) { close(fd); return false; }
    X509 *cert = PEM_read_X509(input, NULL, NULL, NULL);
    fclose(input);
    bool match = cert && X509_check_ip_asc(cert, address, 0) == 1;
    X509_free(cert);
    return match;
}

static bool exact_host(const struct config *config, const struct current *incumbent)
{
    uint32_t a, b;
    if (strcmp(config->device, incumbent->config.device) ||
        (!strcmp(incumbent->mode, "link-local")) ||
        config->prefix != incumbent->config.prefix ||
        !parse_ipv4(config->address, &a) || !parse_ipv4(incumbent->config.address, &b) ||
        a == b || (*config->gateway && !strcmp(config->gateway, incumbent->config.address))) return false;
    uint32_t mask = UINT32_MAX << (32 - config->prefix);
    return (a & mask) == (b & mask);
}

static bool take_current(struct current *value)
{
    char output[128], extra;
    memset(value, 0, sizeof(*value));
    if (native("current", NULL, output, sizeof(output)) ||
        sscanf(output, "%4s %15s %11s %d %c", value->config.device, value->config.address,
               value->mode, &value->config.prefix, &extra) != 4) return false;
    return true;
}

static bool known_current(const struct current *value)
{
    return (!strcmp(value->config.device, "eth0") || !strcmp(value->config.device, "eth1")) &&
           (!strcmp(value->mode, "dhcp") || !strcmp(value->mode, "static") || !strcmp(value->mode, "link-local")) &&
           value->config.prefix >= 1 && value->config.prefix <= 32;
}

static int protected_read(const char *path, char *text, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return errno == ENOENT ? 0 : -1;
    struct stat details;
    ssize_t count = -1;
    if (fstat(fd, &details) == 0 && S_ISREG(details.st_mode) && details.st_uid == 0 &&
        details.st_gid == 0 && (details.st_mode & 07777) == 0600 && details.st_nlink == 1)
        count = read(fd, text, size);
    close(fd);
    if (count <= 0 || (size_t)count >= size || memchr(text, 0, (size_t)count)) return -1;
    text[count] = 0;
    return (int)count;
}

static int directory_sync(const char *path)
{
    int fd = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return -1;
    int result = fsync(fd);
    close(fd);
    return result;
}

static bool durable_write(const char *dir, const char *path, const char *data)
{
    char temp[256];
    int size = snprintf(temp, sizeof(temp), "%s/.network.XXXXXX", dir);
    if (size < 0 || (size_t)size >= sizeof(temp)) return false;
    int fd = mkostemp(temp, O_CLOEXEC);
    if (fd < 0) return false;
    size_t length = strlen(data);
    bool ok = write(fd, data, length) == (ssize_t)length && fsync(fd) == 0;
    if (close(fd) != 0) ok = false;
    if (ok && rename(temp, path) == 0) return directory_sync(dir) == 0;
    unlink(temp);
    return false;
}

static const char *optional(const char *value)
{
    return *value ? value : "-";
}

static bool config_line(const char *line, struct config *config)
{
    char extra;
    memset(config, 0, sizeof(*config));
    if (sscanf(line, "%4s %15s %d %15s %15s %c", config->device, config->address,
               &config->prefix, config->gateway, config->dns, &extra) != 5) return false;
    if (!strcmp(config->gateway, "-")) *config->gateway = 0;
    if (!strcmp(config->dns, "-")) *config->dns = 0;
    return valid_config(config);
}

static bool token_match(const char *token)
{
    return token && strlen(token) == TOKEN_SIZE && strspn(token, "0123456789abcdef") == TOKEN_SIZE;
}

static int saved_config(struct config *config, char token[TOKEN_SIZE + 1], char hash[65])
{
    char data[160];
    int count = protected_read(SAVED, data, sizeof(data));
    if (count == 0 && hash) strcpy(hash, "-");
    if (count <= 0) return count;
    if (hash) {
        unsigned char digest[SHA256_DIGEST_LENGTH];
        if (!SHA256((const unsigned char *)data, (size_t)count, digest)) return -1;
        for (size_t n = 0; n < sizeof(digest); n++) snprintf(hash + n * 2, 3, "%02x", digest[n]);
    }
    char *separator = strrchr(data, ' ');
    if (separator && !strcmp(separator, " native\n")) {
        separator[0] = '\n';
        separator[1] = '\0';
        separator = strrchr(data, ' ');
    }
    if (!separator || strlen(separator + 1) != TOKEN_SIZE + 1 ||
        separator[TOKEN_SIZE + 1] != '\n') return -1;
    separator[TOKEN_SIZE + 1] = 0;
    if (!token_match(separator + 1)) return -1;
    if (token) strcpy(token, separator + 1);
    *separator = 0;
    return config_line(data, config) ? 1 : -1;
}

static int read_trial(struct trial *trial)
{
    char text[328];
    memset(trial, 0, sizeof(*trial));
    int count = protected_read(TRIAL, text, sizeof(text));
    if (count <= 0) return count;
    char *second = strchr(text, '\n');
    if (!second) return -1;
    *second++ = 0;
    int consumed = 0;
    if (!config_line(text, &trial->config) ||
        sscanf(second, "%32s %64s %lld %4s %15s %11s %d%n", trial->token, trial->saved_hash, &trial->deadline,
               trial->incumbent.config.device, trial->incumbent.config.address,
               trial->incumbent.mode, &trial->incumbent.config.prefix, &consumed) != 7 ||
        !token_match(trial->token) || !known_current(&trial->incumbent)) return -1;
    char *rest = second + consumed;
    if (!strcmp(rest, "\n")) return 1;
    char *newline = strchr(rest, '\n');
    if (*rest != ' ' || !newline || newline[1]) return -1;
    *newline = 0;
    trial->web_port = parse_port(rest + 1);
    if (!trial->web_port) return -1;
    return 1;
}

static bool same_current(const struct current *a, const struct current *b)
{
    return a->config.prefix == b->config.prefix && !strcmp(a->config.device, b->config.device) &&
           !strcmp(a->config.address, b->config.address) && !strcmp(a->mode, b->mode);
}

static bool same_config(const struct config *a, const struct config *b)
{
    return a->prefix == b->prefix && !strcmp(a->device, b->device) && !strcmp(a->address, b->address) &&
           !strcmp(a->gateway, b->gateway) && !strcmp(a->dns, b->dns);
}

static int runtime_lock(void)
{
    if (mkdir(EDIT, 0700) != 0 && errno != EEXIST) return -1;
    int fd = open(EDIT, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return -1;
    struct stat details;
    if (fstat(fd, &details) != 0 || details.st_uid != 0 || details.st_gid != 0 ||
        (details.st_mode & 07777) != 0700 || flock(fd, LOCK_EX) != 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static bool discard_trial(const struct trial *trial, bool retain_saved)
{
    struct config saved;
    char saved_token[TOKEN_SIZE + 1];
    if (!retain_saved || saved_config(&saved, saved_token, NULL) != 1 ||
        strcmp(trial->token, saved_token) || !same_config(&trial->config, &saved))
        if (native("cancel", NULL, NULL, 0)) return false;
    return unlink(TRIAL) == 0 || errno == ENOENT;
}

static bool arm_expiration(const struct trial *trial, int lock)
{
    int handshake[2];
    if (pipe2(handshake, O_CLOEXEC) != 0) return false;
    pid_t worker = fork();
    if (!worker) {
        close(lock);
        close(handshake[0]);
        int sink = open("/dev/null", O_RDWR);
        if (setsid() >= 0 && sink >= 0 && dup2(sink, STDIN_FILENO) >= 0 &&
            dup2(sink, STDOUT_FILENO) >= 0 && dup2(sink, STDERR_FILENO) >= 0) {
            if (sink > STDERR_FILENO) close(sink);
            char *const args[] = {CONTROL, "expire", (char *)trial->token, NULL};
            execve(CONTROL, args, clean_env);
        }
        ssize_t written;
        do { written = write(handshake[1], "E", 1); } while (written < 0 && errno == EINTR);
        _exit(127);
    }
    close(handshake[1]);
    char result;
    ssize_t count;
    do { count = read(handshake[0], &result, 1); } while (count < 0 && errno == EINTR);
    close(handshake[0]);
    return worker > 0 && count == 0;
}

static void expire(const char *token)
{
    struct trial trial;
    int lock = runtime_lock();
    if (lock < 0 || !token_match(token) || read_trial(&trial) != 1 || strcmp(token, trial.token)) return;
    struct timespec deadline = {.tv_sec = trial.deadline};
    close(lock);
    int result;
    do { result = clock_nanosleep(CLOCK_BOOTTIME, TIMER_ABSTIME, &deadline, NULL); } while (result == EINTR);
    if (result != 0) return;
    lock = runtime_lock();
    if (lock < 0) return;
    if (read_trial(&trial) == 1 && !strcmp(token, trial.token) && monotonic_seconds() >= trial.deadline)
        (void)discard_trial(&trial, true);
    close(lock);
}

static json_t *json_config(const struct config *config)
{
    return json_pack("{s:s,s:s,s:i,s:s,s:s}", "interface", config->device, "address", config->address,
                     "prefix", config->prefix, "gateway", config->gateway, "dns", config->dns);
}

static json_t *report(const struct trial *trial, unsigned web_port, bool available)
{
    struct current current;
    struct config saved;
    bool online = take_current(&current) && known_current(&current);
    int has_saved = saved_config(&saved, NULL, NULL);
    json_t *pending = json_null();
    if (trial) {
        long long seconds = trial->deadline - monotonic_seconds();
        char url[40];
        snprintf(url, sizeof(url), "https://%s:%u/", trial->config.address, trial->web_port ? trial->web_port : 8443);
        pending = json_config(&trial->config);
        json_object_set_new(pending, "token", json_string(trial->token));
        json_object_set_new(pending, "url", json_string(url));
        json_object_set_new(pending, "native", json_boolean(trial->web_port != 0));
        json_object_set_new(pending, "seconds_left", json_integer(seconds < 0 ? 0 : seconds));
    }
    json_t *active = json_pack("{s:s,s:s,s:s}", "interface", online ? current.config.device : "",
                              "address", online ? current.config.address : "",
                              "mode", online ? current.mode : "unavailable");
    bool restarting = has_saved == 1 &&
                      (!online || strcmp(current.mode, "static") || strcmp(current.config.address, saved.address) ||
                       strcmp(current.config.device, saved.device) || current.config.prefix != saved.prefix);
    if (has_saved == 0 && online && !strcmp(current.mode, "static")) restarting = true;
    return json_pack("{s:o,s:o,s:o,s:b,s:b,s:b,s:i,s:b}", "current", active, "saved", has_saved == 1 ? json_config(&saved) : json_null(),
                     "trial", pending, "restart_required", restarting, "dhcp_fallback", access(FALLBACK, F_OK) == 0,
                     "native", web_port != 0, "web_port", web_port ? web_port : 8443, "can_trial", available);
}

static json_t *body(void)
{
    char input[1025];
    size_t count = fread(input, 1, sizeof(input), stdin);
    if (ferror(stdin) || count == sizeof(input) || memchr(input, 0, count))
        failure(2, "input", "Richiesta di rete non valida.");
    json_t *value = json_loadb(input, count, JSON_REJECT_DUPLICATES, NULL);
    if (!json_is_object(value)) failure(2, "input", "Richiesta di rete non valida.");
    return value;
}

static const char *field(json_t *value, const char *key)
{
    json_t *item = json_object_get(value, key);
    const char *text = json_string_value(item);
    return text && strlen(text) == json_string_length(item) ? text : NULL;
}

static bool load_input(struct config *config, json_t *value)
{
    memset(config, 0, sizeof(*config));
    const char *iface = field(value, "interface"), *ip = field(value, "address");
    const char *gw = field(value, "gateway"), *dns = field(value, "dns");
    json_t *prefix = json_object_get(value, "prefix");
    if (json_object_size(value) != 5 || !iface || !ip || !gw || !dns || !json_is_integer(prefix) ||
        json_integer_value(prefix) < 8 || json_integer_value(prefix) > 30 ||
        strlen(iface) >= sizeof(config->device) || strlen(ip) >= sizeof(config->address) ||
        strlen(gw) >= sizeof(config->gateway) || strlen(dns) >= sizeof(config->dns)) return false;
    snprintf(config->device, sizeof(config->device), "%s", iface);
    snprintf(config->address, sizeof(config->address), "%s", ip);
    snprintf(config->gateway, sizeof(config->gateway), "%s", gw);
    snprintf(config->dns, sizeof(config->dns), "%s", dns);
    config->prefix = (int)json_integer_value(prefix);
    return valid_config(config);
}

static int require_state(void)
{
    char *const args[] = {REQUIRE, "require", NULL};
    return run(args, NULL, 0);
}

static bool reserve_trial(struct trial *trial)
{
    unsigned char random[TOKEN_SIZE / 2];
    if (getrandom(random, sizeof(random), 0) != sizeof(random)) return false;
    for (size_t i = 0; i < sizeof(random); i++) snprintf(trial->token + i * 2, 3, "%02x", random[i]);
    trial->deadline = monotonic_seconds() + TRIAL_SECONDS;
    const struct config *config = &trial->config;
    char state[328], endpoint[16] = "";
    if (trial->web_port) snprintf(endpoint, sizeof(endpoint), " %u", trial->web_port);
    snprintf(state, sizeof(state), "%s %s %d %s %s\n%s %s %lld %s %s %s %d%s\n",
             config->device, config->address, config->prefix, optional(config->gateway), optional(config->dns),
             trial->token, trial->saved_hash, trial->deadline, trial->incumbent.config.device, trial->incumbent.config.address,
             trial->incumbent.mode, trial->incumbent.config.prefix, endpoint);
    return durable_write(EDIT, TRIAL, state);
}

static void send_result(json_t *value)
{
    if (!value || json_dumpf(value, stdout, JSON_COMPACT | JSON_ENSURE_ASCII) != 0 || puts("") == EOF)
        exit(4);
}

int main(int argc, char **argv)
{
    umask(077);
    if (geteuid() != 0 || argc < 2) return 2;
    const char *op = argv[1];
    if (!strcmp(op, "check") && (argc == 7 || (argc == 8 && !strcmp(argv[7], "native")))) {
        char trailing;
        int prefix;
        if (sscanf(argv[4], "%d%c", &prefix, &trailing) != 1) return 2;
        struct config candidate = {.prefix = prefix};
        char line[120];
        int size = snprintf(line, sizeof(line), "%s %s %d %s %s", argv[2], argv[3], prefix, argv[5], argv[6]);
        return size > 0 && (size_t)size < sizeof(line) && config_line(line, &candidate) &&
               (argc == 8 ? native("native-boot-ready", NULL, NULL, 0) == 0 : cert_matches(candidate.address)) ? 0 : 2;
    }
    if (!strcmp(op, "expire") && argc == 3) { expire(argv[2]); return 0; }
    unsigned web_port = 0;
    if (!strncmp(op, "native-", 7)) {
        uint32_t address;
        op += 7;
        if (argc != 4 || !parse_ipv4(argv[2], &address) || !(web_port = parse_port(argv[3])) ||
            (strcmp(op, "status") && strcmp(op, "trial") && strcmp(op, "confirm") && strcmp(op, "cancel"))) return 2;
    } else if (argc > 3) return 2;
    if (strcmp(op, "status")) {
        int management = open(RUN "/revival-management-transition.lock",
                              O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
        if (management < 0 || flock(management, LOCK_EX | LOCK_NB) < 0 ||
            access(RUN "/revival-remote-access/pending", F_OK) == 0)
            failure(3, "pending", "È in corso una transizione SSH o di alimentazione.");
    }
    if (web_port && strcmp(op, "status")) {
        int web_lock = open(RUN "/revival-observer-service/listener.lock",
                            O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
        if (web_lock < 0 || flock(web_lock, LOCK_EX | LOCK_NB) != 0)
            failure(3, "pending", "Il listener HTTPS è occupato.");
    }
    int lock = runtime_lock();
    if (lock < 0) failure(4, "lock", "Stato di rete temporaneo non disponibile.");
    struct trial trial;
    int active = read_trial(&trial);
    if (active < 0) failure(4, "state", "Prova di rete non leggibile.");
    if (active && monotonic_seconds() >= trial.deadline) {
        if (!discard_trial(&trial, true)) failure(4, "rollback", "Ripristino della prova non riuscito.");
        active = 0;
    }
    if (!strcmp(op, "status")) {
        bool ready = !web_port || (active && trial.web_port == web_port && !strcmp(argv[2], trial.config.address)) ||
                     native_web("native-ready", NULL, argv[2], web_port) == 0;
        send_result(report(active ? &trial : NULL, web_port, ready));
        return 0;
    }
    if (require_state()) failure(4, "state", "Archivio delle impostazioni non disponibile.");
    if (!strcmp(op, "reset") && argc == 2) {
        if (active) failure(3, "pending", "Annullare prima la prova attiva.");
        if (unlink(SAVED) != 0 && errno != ENOENT) failure(4, "write", "Ripristino DHCP non salvato.");
        if (directory_sync(STATE)) failure(4, "write", "Ripristino DHCP non sincronizzato.");
        send_result(report(NULL, 0, true));
        return 0;
    }
    json_auto_t *args = body();
    if (!strcmp(op, "trial")) {
        if (active || access(EDIT "/address", F_OK) == 0)
            failure(3, "pending", "C'è già un indirizzo in prova o in attesa di riavvio.");
        if (!load_input(&trial.config, args))
            failure(2, "ipv4", "Indirizzo, prefisso, gateway o DNS non valido.");
        if (!take_current(&trial.incumbent) || !known_current(&trial.incumbent) ||
            !exact_host(&trial.config, &trial.incumbent))
            failure(2, "lan", "Scegliere un indirizzo libero sulla stessa porta e sottorete LAN.");
        if (web_port) {
            if (strcmp(argv[2], trial.incumbent.config.address) || native_web("native-ready", NULL, argv[2], web_port))
                failure(3, "listener", "La prova nativa richiede il listener attivo con certificato del dispositivo e bind automatico o per interfaccia.");
            trial.web_port = web_port;
        } else if (!cert_matches(trial.config.address)) {
            failure(2, "certificate", "Il certificato HTTPS del NAS deve includere il nuovo indirizzo IP.");
        }
        struct config saved;
        if (saved_config(&saved, NULL, trial.saved_hash) < 0)
            failure(4, "policy", "Configurazione permanente non leggibile.");
        if (!reserve_trial(&trial) || !arm_expiration(&trial, lock)) {
            unlink(TRIAL);
            failure(4, "timer", "Timer per il ripristino non disponibile.");
        }
        if (web_port ? native_web("native-trial", &trial.config, argv[2], web_port) :
                       native("trial", &trial.config, NULL, 0)) {
            if (!discard_trial(&trial, false))
                failure(4, "rollback", "Pulizia della prova non riuscita. Ripristino in attesa.");
            failure(4, "probe", "Prova non avviata. Verificare indirizzo libero, link e servizi.");
        }
        if (monotonic_seconds() >= trial.deadline) {
            if (!discard_trial(&trial, false)) failure(4, "rollback", "Ripristino della prova non riuscito.");
            failure(3, "expired", "Prova scaduta durante l'avvio.");
        }
        send_result(report(&trial, web_port, true));
        return 0;
    }
    const char *token = field(args, "token");
    if (json_object_size(args) != 1 || !token_match(token)) failure(2, "token", "Codice della prova non valido.");
    if (!active || strcmp(token, trial.token)) failure(3, "expired", "Prova scaduta o cambiata.");
    if (trial.web_port != web_port) failure(3, "listener", "Usare il listener che ha aperto la prova.");
    if (!strcmp(op, "cancel")) {
        if ((web_port && strcmp(argv[2], trial.incumbent.config.address)) ||
            (!web_port && argc == 3 && !strcmp(argv[2], trial.config.address)))
            failure(3, "destination", "Tornare all'indirizzo precedente per annullare la prova.");
        if (!discard_trial(&trial, false)) failure(4, "rollback", "Ripristino della prova non riuscito.");
    } else if (!strcmp(op, "confirm")) {
        struct current current;
        struct config saved;
        char saved_hash[65];
        if ((!web_port && argc != 3) || strcmp(argv[2], trial.config.address))
            failure(3, "destination", "Aprire il nuovo indirizzo HTTPS per confermare la prova.");
        if (!take_current(&current) || !same_current(&current, &trial.incumbent) ||
            (web_port ? native_web("verify-native-trial", &trial.config, trial.incumbent.config.address, web_port) :
                        (native("verify-trial", &trial.config, NULL, 0) || !cert_matches(trial.config.address))) ||
            saved_config(&saved, NULL, saved_hash) < 0 || strcmp(saved_hash, trial.saved_hash))
            failure(3, "drift", "Collegamento o impostazioni cambiati durante la prova.");
        const struct config *config = &trial.config;
        char policy[160];
        snprintf(policy, sizeof(policy), "%s %s %d %s %s %s%s\n", config->device, config->address,
                 config->prefix, optional(config->gateway), optional(config->dns), trial.token, web_port ? " native" : "");
        if (!durable_write(STATE, SAVED, policy)) failure(4, "write", "Configurazione permanente non sincronizzata.");
        if (unlink(TRIAL) != 0) failure(4, "write", "Configurazione salvata, chiusura della prova non riuscita.");
    } else {
        failure(2, "action", "Operazione di rete sconosciuta.");
    }
    send_result(report(NULL, web_port, !web_port || native_web("native-ready", NULL, argv[2], web_port) == 0));
    return 0;
}
