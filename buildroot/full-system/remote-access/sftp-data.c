#define _GNU_SOURCE
#include "../access/publication.h"
#include "../access/native-ids.h"
#include "../access/share-policy.h"
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <limits.h>
#include <net/if.h>
#include <openssl/sha.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/file.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/vfs.h>
#include <sys/wait.h>
#include <syslog.h>
#include <time.h>
#include <unistd.h>

#ifndef SYS_openat2
#define SYS_openat2 437
#endif
#ifndef SYS_pidfd_open
#define SYS_pidfd_open 434
#endif
#ifndef SYS_pidfd_send_signal
#define SYS_pidfd_send_signal 424
#endif
#ifndef STATE
#define STATE "/var/lib/revival-state"
#endif
#ifndef RUN
#define RUN "/run"
#endif
#ifndef DATA
#define DATA "/srv/revival/data"
#endif
#ifndef SFTP_PORT
#define SFTP_PORT 2223
#endif
#define STATE_FILE "sftp-access.json"
#define PORT_FILE "sftp-data-port.json"
#define RUNTIME RUN "/revival-sftp"
#define JAILS RUNTIME "/jails"
#define CONFIG JAILS "/.sshd_config"
#define PRIVSEP RUNTIME "/privsep"
#define NS RUNTIME "/namespace"
#define PID RUNTIME "/sshd.pid"
#define HOSTKEY STATE "/sftp-host-ed25519"
#define SSHD "/usr/sbin/sshd"
#define KEYGEN "/usr/libexec/revival/sftp-keygen"
#define VOLUME "/usr/libexec/revival/sftp-volume"
#define ACCOUNT_TOOL "/usr/sbin/revival-accounts"
#define STATE_TOOL "/usr/sbin/revival-state"
#define REMOTE_TOOL "/usr/libexec/revival/remote-access"
#define LIMIT (32768U)
#define MAX_ACCOUNTS 32

struct policy {
    bool enabled;
    unsigned port;
    size_t count;
    uid_t uids[MAX_ACCOUNTS];
    size_t share_count;
    struct share_entry shares[SHARE_POLICY_MAX_SHARES];
};
struct network {
    char address[INET_ADDRSTRLEN], cidr[INET_ADDRSTRLEN + 4];
};
struct endpoint {
    char address[INET_ADDRSTRLEN];
    unsigned port;
};

static int reply_error(const char *error, int status)
{
    printf("{\"error\":\"%s\"}\n", error);
    return status;
}

static int run(char *const args[], int fd)
{
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (!pid) {
        int null = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (null < 0 || dup2(null, STDIN_FILENO) < 0 ||
            dup2(fd < 0 ? null : fd, STDOUT_FILENO) < 0)
            _exit(127);
        execv(args[0], args);
        _exit(127);
    }
    int status;
    while (waitpid(pid, &status, 0) < 0)
        if (errno != EINTR) return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static json_t *capture(const char *path, const char *action)
{
    char *const args[] = {(char *)path, (char *)action, NULL};
    /* Each native producer has a bounded report smaller than PIPE_BUF only
       in the common case. A separate child allows the pipe to drain. */
    int p[2];
    if (pipe2(p, O_CLOEXEC)) return NULL;
    pid_t pid = fork();
    if (!pid) {
        close(p[0]);
        int null = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (null < 0 || dup2(null, STDIN_FILENO) < 0 || dup2(null, STDERR_FILENO) < 0 ||
            dup2(p[1], STDOUT_FILENO) < 0) _exit(127);
        execv(args[0], args);
        _exit(127);
    }
    close(p[1]);
    json_t *doc = pid < 0 ? NULL : json_loadfd(p[0], JSON_REJECT_DUPLICATES, NULL);
    close(p[0]);
    if (pid < 0) return NULL;
    int status;
    while (waitpid(pid, &status, 0) < 0)
        if (errno != EINTR) { json_decref(doc); return NULL; }
    if (!WIFEXITED(status) || WEXITSTATUS(status)) {
        json_decref(doc);
        return NULL;
    }
    return doc;
}

static bool regular(int fd, mode_t mode)
{
    struct stat st;
    return fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_uid == 0 &&
           st.st_gid == 0 && st.st_nlink == 1 && (st.st_mode & 07777) == mode &&
           st.st_size >= 0 && st.st_size <= (off_t)LIMIT;
}

static bool root_dir(const char *path, mode_t mode)
{
    struct stat st;
    if (!mkdir(path, mode)) {
        if (chmod(path, mode)) return false;
    } else if (errno != EEXIST) return false;
    return lstat(path, &st) == 0 && S_ISDIR(st.st_mode) && st.st_uid == 0 &&
           st.st_gid == 0 && (st.st_mode & 07777) == mode;
}

static int state_open(bool exclusive)
{
    char *const require[] = {STATE_TOOL, "require", NULL};
    if (run(require, -1)) return -1;
    int fd = open(STATE, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return -1;
    struct stat st;
    if (fstat(fd, &st) || st.st_uid || st.st_gid || (st.st_mode & 07777) != 0700 ||
        (exclusive && flock(fd, LOCK_EX | LOCK_NB))) {
        close(fd);
        return -1;
    }
    return fd;
}

static int lifecycle(void)
{
    if (!root_dir(RUNTIME, 0711)) return -1;
    int fd = open(RUNTIME "/lock", O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (fd >= 0 && (!regular(fd, 0600) || flock(fd, LOCK_EX | LOCK_NB))) {
        close(fd);
        return -1;
    }
    return fd;
}

static const char *string(const json_t *obj, const char *key)
{
    const json_t *value = json_object_get(obj, key);
    const char *text = json_string_value(value);
    return text && strlen(text) == json_string_length(value) ? text : NULL;
}

static bool extract_id(const json_t *value, unsigned lower, unsigned upper, unsigned *out)
{
    if (!json_is_integer(value)) return false;
    json_int_t raw = json_integer_value(value);
    if (raw < lower || raw > upper) return false;
    *out = (unsigned)raw;
    return true;
}

static bool public_name(const char *name)
{
    const char alphabet[] = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
    return name && *name && strchr(alphabet, name[0]) && strlen(name) <= SHARE_POLICY_MAX_NAME &&
           strspn(name, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_") == strlen(name);
}

static bool account_name(const char *name)
{
    return name && name[0] >= 'a' && name[0] <= 'z' && strlen(name) <= 24 &&
           strspn(name, "abcdefghijklmnopqrstuvwxyz0123456789-_") == strlen(name);
}

static bool parse_policy(const json_t *record, bool request, struct policy *out)
{
    memset(out, 0, sizeof(*out));
    if (!json_is_object(record) || json_object_size(record) !=
        (request ? 4u + (json_object_get(record, "port") != NULL) : 3u))
        return false;
    const json_t *enabled = json_object_get(record, "enabled");
    const json_t *uids = json_object_get(record, "accounts");
    const json_t *shares = json_object_get(record, "shares");
    if (!json_is_boolean(enabled) || !json_is_array(uids) || json_array_size(uids) > MAX_ACCOUNTS ||
        !json_is_array(shares) || json_array_size(shares) > SHARE_POLICY_MAX_SHARES) return false;
    out->enabled = json_is_true(enabled);
    size_t i;
    json_t *row;
    json_array_foreach(uids, i, row) {
        unsigned uid;
        if (!extract_id(row, MIN_NATIVE_UID, MAX_NATIVE_UID, &uid)) return false;
        for (size_t j = 0; j < i; ++j) if (out->uids[j] == uid) return false;
        out->uids[out->count++] = uid;
    }
    json_array_foreach(shares, i, row) {
        struct share_entry *entry = &out->shares[i];
        const char *name = string(row, "name"), *directory = string(row, "directory");
        json_t *groups = json_object_get(row, "groups");
        if (!json_is_object(row) || json_object_size(row) != 3 || !public_name(name) ||
            !directory || (*directory && !share_policy_directory_path(directory)) ||
            !json_is_array(groups) || !json_array_size(groups) ||
            json_array_size(groups) > SHARE_POLICY_MAX_GROUPS) return false;
        for (size_t j = 0; j < i; ++j)
            if (!strcasecmp(out->shares[j].name, name) || !strcmp(out->shares[j].directory, directory)) return false;
        strcpy(entry->name, name);
        strcpy(entry->directory, directory);
        size_t group_index;
        json_t *grant;
        json_array_foreach(groups, group_index, grant) {
            unsigned gid;
            const char *permission = string(grant, "permission");
            if (!json_is_object(grant) || json_object_size(grant) != 2 ||
                !extract_id(json_object_get(grant, "gid"), MANAGED_FIRST_GID, MANAGED_LAST_GID, &gid) ||
                !permission || (strcmp(permission, "read") && strcmp(permission, "write")))
                return false;
            for (size_t j = 0; j < group_index; ++j)
                if (entry->groups[j].gid == gid) return false;
            entry->groups[entry->group_count++] = (struct share_group){
                .gid = gid, .permission = !strcmp(permission, "write") ? SHARE_WRITE : SHARE_READ
            };
        }
        ++out->share_count;
    }
    return true;
}

static json_t *read_record(int state, const char *name)
{
    int fd = openat(state, name, O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC | O_RDONLY);
    if (fd < 0) return errno == ENOENT ? json_null() : NULL;
    json_t *record = regular(fd, 0600) ? json_loadfd(fd, JSON_REJECT_DUPLICATES, NULL) : NULL;
    close(fd);
    return record;
}

static bool store(int state, const char *name, const json_t *record)
{
    if (json_is_null(record))
        return (!unlinkat(state, name, 0) || errno == ENOENT) && !fsync(state);
    char temporary[] = STATE "/.sftp-access.XXXXXX";
    int fd = mkostemp(temporary, O_CLOEXEC);
    if (fd < 0) return false;
    bool ok = json_dumpfd(record, fd, JSON_COMPACT | JSON_SORT_KEYS) == 0 && !fsync(fd);
    if (close(fd)) ok = false;
    if (ok) ok = !renameat(AT_FDCWD, temporary, state, name) && !fsync(state);
    if (!ok) unlink(temporary);
    return ok;
}

static bool revision(const json_t *record, const json_t *accounts, unsigned port, char out[65])
{
    const char *native = string(accounts, "revision");
    char *encoded = json_dumps(record, JSON_COMPACT | JSON_SORT_KEYS);
    if (!encoded) return false;
    unsigned char hash[SHA256_DIGEST_LENGTH];
    char envelope[LIMIT + 128];
    int length = snprintf(envelope, sizeof(envelope), "%s\n%s\n%u", encoded, native ? native : "", port);
    free(encoded);
    if (length < 0 || (size_t)length >= sizeof(envelope)) return false;
    SHA256((unsigned char *)envelope, length, hash);
    for (size_t i = 0; i < sizeof(hash); ++i) snprintf(out + 2*i, 3, "%02x", hash[i]);
    return true;
}

static bool configured_port(const json_t *metadata, const json_t *policy, unsigned *port)
{
    if (json_is_null(metadata)) {
        *port = SFTP_PORT;
        return true;
    }
    if (!extract_id(json_object_get(metadata, "port"), 1024, 65535, port))
        return false;
    if (json_object_size(metadata) == 1)
        return true;
    const char *pending = string(metadata, "policy");
    unsigned previous;
    char digest[65];
    if (json_object_size(metadata) != 3 || !pending || strlen(pending) != 64 ||
        strspn(pending, "0123456789abcdef") != 64 ||
        !extract_id(json_object_get(metadata, "previous_port"), 1024, 65535, &previous) ||
        !revision(policy, NULL, 0, digest)) return false;
    if (strcmp(digest, pending)) *port = previous;
    return true;
}

static bool save_policy(int state, const json_t *before, const json_t *after,
                        const json_t *metadata, unsigned old_port, unsigned new_port)
{
    bool policy_changed = !json_equal(before, after);
    bool write_port = old_port != new_port || json_object_size(metadata) > 1;
    if (!write_port)
        return !policy_changed || store(state, STATE_FILE, after);
    json_auto_t *result = json_pack("{s:i}", "port", (int)new_port);
    if (!result) return false;
    if (!policy_changed)
        return store(state, PORT_FILE, result);

    /* The old image can still read the grants. While the sidecar rename and
       grants rename are separate, the grants digest decides which port they
       belong to if the system stops between those two writes. */
    char digest[65];
    if (!revision(after, NULL, 0, digest)) return false;
    json_auto_t *pending = json_pack("{s:i,s:s,s:i}", "port", (int)new_port,
                                     "policy", digest, "previous_port", (int)old_port);
    return pending && store(state, PORT_FILE, pending) && store(state, STATE_FILE, after) &&
           store(state, PORT_FILE, result);
}

static json_t *indexed(json_t *objects, const char *key, unsigned id)
{
    size_t i;
    json_t *row;
    json_array_foreach(objects, i, row)
        if (json_integer_value(json_object_get(row, key)) == (json_int_t)id) return row;
    return NULL;
}

static enum share_permission grant(const struct share_entry *share, json_t *groups, const char *user)
{
    enum share_permission permit = SHARE_NONE;
    for (size_t i = 0; i < share->group_count; ++i) {
        const struct share_group *entry = &share->groups[i];
        json_t *members = json_object_get(indexed(groups, "gid", entry->gid), "members");
        size_t j;
        json_t *member;
        json_array_foreach(members, j, member) {
            const char *name = json_string_value(member);
            if (name && !strcmp(user, name) && entry->permission > permit) permit = entry->permission;
        }
    }
    return permit;
}

static bool network_address(struct network *result)
{
    int fd = open(RUN "/interface", O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return false;
    struct stat record;
    char text[64] = {0};
    ssize_t size = fstat(fd, &record) == 0 && S_ISREG(record.st_mode) && record.st_uid == 0 &&
                   record.st_gid == 0 && !(record.st_mode & 0022) && record.st_nlink == 1 ?
                   read(fd, text, sizeof(text)-1) : -1;
    close(fd);
    char iface[IFNAMSIZ], address[INET_ADDRSTRLEN], mode[12], extra;
    struct in_addr ip;
    if (size <= 0 || text[size-1] != '\n' || memchr(text, 0, (size_t)size) ||
        sscanf(text, "%15s %15s %11s %c", iface, address, mode, &extra) != 3 ||
        (strcmp(iface, "eth0") && strcmp(iface, "eth1")) ||
        (strcmp(mode, "static") && strcmp(mode, "dhcp")) ||
        inet_pton(AF_INET, address, &ip) != 1) return false;
    uint32_t value = ntohl(ip.s_addr);
    if ((value >> 24) != 10 && (value >> 20) != 0xac1 && (value >> 16) != 0xc0a8)
        return false;
    struct ifaddrs *list;
    if (getifaddrs(&list)) return false;
    bool found = false;
    for (struct ifaddrs *it = list; it; it = it->ifa_next) {
        if (strcmp(it->ifa_name, iface) || !it->ifa_addr || !it->ifa_netmask || it->ifa_addr->sa_family != AF_INET ||
            !(it->ifa_flags & IFF_UP) ||
            ((struct sockaddr_in *)it->ifa_addr)->sin_addr.s_addr != ip.s_addr) continue;
        uint32_t mask = ntohl(((struct sockaddr_in *)it->ifa_netmask)->sin_addr.s_addr);
        uint32_t remainder = ~mask;
        if (!mask || (remainder & (remainder + 1))) break;
        unsigned bits = (unsigned)__builtin_popcount(mask);
        struct in_addr local = {.s_addr = htonl(value & mask)};
        char host[INET_ADDRSTRLEN];
        if (!inet_ntop(AF_INET, &local, host, sizeof(host))) break;
        snprintf(result->cidr, sizeof(result->cidr), "%s/%u", host, bits);
        strcpy(result->address, address);
        found = true;
        break;
    }
    freeifaddrs(list);
    return found;
}

static int pinned(int base, const char *path, uint64_t resolve)
{
    struct { uint64_t flags, mode, resolve; } how = {
        O_PATH | O_DIRECTORY | O_CLOEXEC, 0, resolve | 0x04 | 0x02
    };
    return (int)syscall(SYS_openat2, base, path, &how, sizeof(how));
}

static unsigned long long mount_id(int fd)
{
    char path[64], line[96];
    snprintf(path, sizeof(path), "/proc/self/fdinfo/%d", fd);
    FILE *f = fopen(path, "re");
    if (!f) return 0;
    unsigned long long id = 0;
    while (fgets(line, sizeof(line), f))
        if (sscanf(line, "mnt_id: %llu", &id) == 1) break;
    fclose(f);
    return id;
}

static int data_volume(void)
{
    int pipefd[2];
    if (pipe2(pipefd, O_CLOEXEC)) return -1;
    char *const cmd[] = {VOLUME, NULL};
    int status = run(cmd, pipefd[1]);
    close(pipefd[1]);
    char text[32] = {0};
    ssize_t size = read(pipefd[0], text, sizeof(text)-1);
    close(pipefd[0]);
    unsigned long long expected = 0;
    if (status || size < 2 || text[size-1] != '\n') return -1;
    text[size-1] = 0;
    if (strspn(text, "0123456789") != (size_t)size-1 ||
        !(expected = strtoull(text, NULL, 10))) return -1;
    int fd = pinned(AT_FDCWD, DATA, 0);
    if (fd >= 0 && mount_id(fd) != expected) { close(fd); return -1; }
    return fd;
}

static bool namespace_pin(struct stat *identity)
{
    struct statfs fs;
    struct stat host;
    return !statfs(NS, &fs) && (unsigned long)fs.f_type == 0x6e736673UL &&
           !stat(NS, identity) && !stat("/proc/self/ns/mnt", &host) &&
           (host.st_dev != identity->st_dev || host.st_ino != identity->st_ino);
}

static bool in_namespace(const char *pid, const struct stat *identity)
{
    char path[64];
    struct stat observed;
    snprintf(path, sizeof(path), "/proc/%.10s/ns/mnt", pid);
    return !stat(path, &observed) && observed.st_dev == identity->st_dev &&
           observed.st_ino == identity->st_ino;
}

static pid_t owned_listener(void)
{
    struct stat identity;
    if (!namespace_pin(&identity)) return 0;
    int fd = open(PID, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return 0;
    char text[24] = {0};
    ssize_t size = read(fd, text, sizeof(text)-1);
    struct stat info;
    bool valid = !fstat(fd, &info) && S_ISREG(info.st_mode) && !info.st_uid &&
                 info.st_nlink == 1 && !(info.st_mode & 0022);
    close(fd);
    if (!valid || size < 2 || text[size-1] != '\n') return 0;
    text[size-1] = 0;
    long pid = strtol(text, NULL, 10);
    if (strspn(text, "0123456789") != strlen(text) || pid <= 1 || pid > INT_MAX ||
        !in_namespace(text, &identity)) return 0;
    char path[64];
    snprintf(path, sizeof(path), "/proc/%ld/exe", pid);
    struct stat expected, actual;
    if (stat(SSHD, &expected) || stat(path, &actual) ||
        expected.st_dev != actual.st_dev || expected.st_ino != actual.st_ino)
        return 0;
    return (pid_t)pid;
}

static bool active_endpoint(struct endpoint *endpoint)
{
    pid_t pid = owned_listener();
    if (!pid) return false;
    char path[sizeof(CONFIG) + 32];
    snprintf(path, sizeof(path), "/proc/%ld/root%s", (long)pid, CONFIG);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return false;
    FILE *config = regular(fd, 0600) ? fdopen(fd, "r") : NULL;
    if (!config) {
        close(fd);
        return false;
    }
    struct in_addr address;
    bool valid = fscanf(config, "AddressFamily inet\nListenAddress %15s\nPort %u",
                        endpoint->address, &endpoint->port) == 2 &&
                 endpoint->port >= 1024 && endpoint->port <= 65535 &&
                 inet_pton(AF_INET, endpoint->address, &address) == 1;
    fclose(config);
    return valid;
}

static const char *port_conflict(unsigned port, const char *address)
{
    if (port == 2222) return "sftp_port_reserved";
    json_auto_t *remote = capture(REMOTE_TOOL, "status");
    const json_t *ssh = json_object_get(remote, "ssh");
    const json_t *trial = json_object_get(remote, "trial");
    unsigned saved;
    if (!extract_id(json_object_get(ssh, "port"), 1024, 65535, &saved))
        return "sftp_port_check_unavailable";
    if (port == saved || json_integer_value(json_object_get(ssh, "active_port")) == port ||
        (json_is_true(json_object_get(trial, "enabled")) &&
         json_integer_value(json_object_get(trial, "port")) == port))
        return "sftp_port_reserved";
    if (!address) return NULL;

    struct endpoint active;
    if (active_endpoint(&active) && active.port == port && !strcmp(active.address, address))
        return NULL;

    struct sockaddr_in endpoint = {.sin_family = AF_INET, .sin_port = htons(port)};
    if (inet_pton(AF_INET, address, &endpoint.sin_addr) != 1)
        return "sftp_port_check_unavailable";
    int fd = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0) return "sftp_port_check_unavailable";
    int reuse = 1;
    const char *error = NULL;
    if (setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse)))
        error = "sftp_port_check_unavailable";
    else if (bind(fd, (const struct sockaddr *)&endpoint, sizeof(endpoint)))
        error = errno == EADDRINUSE ? "sftp_port_in_use" : "sftp_port_check_unavailable";
    close(fd);
    return error;
}

static bool stop_service(void)
{
    struct stat identity;
    if (!namespace_pin(&identity)) {
        int marker = open(NS, O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
        if (marker < 0) return errno == ENOENT;
        bool stale = regular(marker, 0600);
        close(marker);
        return stale && !unlink(NS);
    }

    /* Close the listener first. Pinning the namespace prevents inode reuse
       while we close its sessions, including reparented OpenSSH processes. */
    pid_t listener = owned_listener();
    for (unsigned attempt = 0; attempt < 20; ++attempt) {
        if (listener) {
            int fd = (int)syscall(SYS_pidfd_open, listener, 0);
            char id[24];
            snprintf(id, sizeof(id), "%d", (int)listener);
            if (fd >= 0) {
                if (in_namespace(id, &identity))
                    syscall(SYS_pidfd_send_signal, fd, SIGKILL, NULL, 0);
                close(fd);
            }
            listener = 0;
        }
        DIR *proc = opendir("/proc");
        if (!proc) return false;
        bool occupied = false;
        struct dirent *entry;
        while ((entry = readdir(proc))) {
            const char *id = entry->d_name;
            if (!*id || strlen(id) > 10 || strspn(id, "0123456789") != strlen(id) ||
                !in_namespace(id, &identity)) continue;
            occupied = true;
            int fd = (int)syscall(SYS_pidfd_open, atoi(id), 0);
            if (fd >= 0) {
                if (in_namespace(id, &identity))
                    syscall(SYS_pidfd_send_signal, fd, SIGKILL, NULL, 0);
                close(fd);
            }
        }
        closedir(proc);
        if (!occupied) {
            if (umount(NS)) return false;
            unlink(NS);
            unlink(PID);
            return true;
        }
        nanosleep(&(const struct timespec){0, 100000000}, NULL);
    }
    return false;
}

static bool host_key(int state)
{
    int fd = open(HOSTKEY, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (fd >= 0) {
        bool ok = regular(fd, 0600);
        close(fd);
        return ok;
    }
    if (errno != ENOENT) return false;
    char temporary[] = STATE "/.sftp-key.XXXXXX";
    if (!mkdtemp(temporary)) return false;
    char path[sizeof(temporary)+12], pub[sizeof(temporary)+16];
    snprintf(path, sizeof(path), "%s/host-key", temporary);
    snprintf(pub, sizeof(pub), "%s.pub", path);
    char *const command[] = {KEYGEN, "-q", "-t", "ed25519", "-N", "", "-f", path, NULL};
    bool ok = !run(command, -1);
    fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0 || !regular(fd, 0600) || fsync(fd)) ok = false;
    if (fd >= 0) close(fd);
    if (ok) ok = !link(path, HOSTKEY);
    unlink(path);
    unlink(pub);
    rmdir(temporary);
    return ok && !fsync(state);
}

static bool jail_mount(int fd, const char *target, bool writable)
{
    char source[64];
    snprintf(source, sizeof(source), "/proc/self/fd/%d", fd);
    unsigned long flags = MS_BIND | MS_REMOUNT | MS_NOEXEC | MS_NODEV | MS_NOSUID;
    return root_dir(target, 0755) && !mount(source, target, NULL, MS_BIND, NULL) &&
           !mount(NULL, target, NULL, flags | (writable ? 0 : MS_RDONLY), NULL);
}

static bool create_configuration(const struct policy *policy, json_t *accounts,
                                 const struct network *net, int original_volume)
{
    if (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_PRIVATE | MS_REC, NULL) ||
        mount("tmpfs", JAILS, "tmpfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, "mode=0755,size=1m,nr_inodes=1024"))
        return false;
    /* A bind source must belong to this mount namespace. The original
       descriptor still pins the verified volume while we compare the clone. */
    int volume = pinned(AT_FDCWD, DATA, 0);
    struct stat expected, actual;
    if (volume < 0 || fstat(original_volume, &expected) || fstat(volume, &actual) ||
        expected.st_dev != actual.st_dev || expected.st_ino != actual.st_ino) {
        if (volume >= 0) close(volume);
        return false;
    }
    FILE *f = fopen(CONFIG, "wxe");
    if (!f) {
        close(volume);
        return false;
    }
    bool ok = fprintf(f, "AddressFamily inet\nListenAddress %s\nPort %u\n"
                        "HostKey %s\nPidFile %s\n"
                        "PermitRootLogin no\nPasswordAuthentication yes\nPubkeyAuthentication no\n"
                        "KbdInteractiveAuthentication no\nPermitEmptyPasswords no\n"
                        "PermitTTY no\nDisableForwarding yes\nPermitUserRC no\n"
                        "X11Forwarding no\nPermitTunnel no\nLoginGraceTime 20\nMaxAuthTries 4\n"
                        "MaxStartups 4:30:12\nMaxSessions 2\n"
                        "ChrootDirectory %s/%%u\nSubsystem sftp internal-sftp\n"
                        "ForceCommand internal-sftp -d /\n",
                        net->address, policy->port, HOSTKEY, PID, JAILS) > 0;
    bool any = false;
    json_t *users = json_object_get(accounts, "users");
    json_t *groups = json_object_get(accounts, "groups");
    for (size_t i = 0; ok && i < policy->count; ++i) {
        json_t *user = indexed(users, "uid", policy->uids[i]);
        const char *name = string(user, "name");
        if (!account_name(name) || !json_is_true(json_object_get(user, "password_configured"))) continue;
        char jail[sizeof(JAILS)+25];
        snprintf(jail, sizeof(jail), "%s/%s", JAILS, name);
        bool has_share = false;
        for (size_t j = 0; ok && j < policy->share_count; ++j) {
            const struct share_entry *share = &policy->shares[j];
            enum share_permission permission = grant(share, groups, name);
            if (permission == SHARE_NONE) continue;
            if (!has_share && !root_dir(jail, 0755)) { ok = false; break; }
            char target[sizeof(jail) + SHARE_POLICY_MAX_NAME + 1];
            snprintf(target, sizeof(target), "%s/%s", jail, share->name);
            int fd = pinned(volume, share->directory[0] ? share->directory : ".", 0x08 | 0x01);
            ok = fd >= 0 && jail_mount(fd, target, permission == SHARE_WRITE);
            if (fd >= 0) close(fd);
            if (ok) has_share = true;
        }
        if (ok && has_share) {
            ok = fprintf(f, "AllowUsers %s@%s\n", name, net->cidr) > 0;
            any = true;
        }
    }
    close(volume);
    return fclose(f) == 0 && ok && any;
}

static bool eligible(const struct policy *policy, json_t *accounts)
{
    for (size_t i = 0; i < policy->count; ++i) {
        json_t *user = indexed(json_object_get(accounts, "users"), "uid", policy->uids[i]);
        const char *name = string(user, "name");
        if (!account_name(name) || !json_is_true(json_object_get(user, "password_configured"))) continue;
        for (size_t j = 0; j < policy->share_count; ++j)
            if (grant(&policy->shares[j], json_object_get(accounts, "groups"), name) != SHARE_NONE) return true;
    }
    return false;
}

static bool start_service(const struct policy *policy, json_t *accounts, int state, bool must_listen)
{
    struct endpoint active;
    if (!policy->enabled || (active_endpoint(&active) && active.port == policy->port)) return true;
    if (!stop_service()) return false;
    struct network net;
    if (!accounts) return false;
    if (!json_is_true(json_object_get(accounts, "published")) ||
        !eligible(policy, accounts) || !network_address(&net)) return !must_listen;
    const char *conflict = port_conflict(policy->port, net.address);
    if (conflict) {
        syslog(LOG_ERR, "SFTP port %u: %s", policy->port, conflict);
        return false;
    }
    int volume = data_volume();
    if (volume < 0) return !must_listen;
    if (!root_dir(JAILS, 0755) || !root_dir(PRIVSEP, 0755) || !host_key(state)) {
        syslog(LOG_ERR, "runtime directories or host key unavailable");
        close(volume);
        return false;
    }
    int marker = open(NS, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (marker < 0) {
        close(volume);
        return false;
    }
    close(marker);

    int ready[2], go[2];
    if (pipe2(ready, O_CLOEXEC)) {
        unlink(NS); close(volume); return false;
    }
    if (pipe2(go, O_CLOEXEC)) {
        close(ready[0]); close(ready[1]); unlink(NS); close(volume); return false;
    }
    pid_t child = fork();
    if (!child) {
        close(ready[0]); close(go[1]);
        int null = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (null < 0 || setsid() < 0 || dup2(null, 0) < 0 || dup2(null, 1) < 0 || dup2(null, 2) < 0)
            _exit(1);
        if (!create_configuration(policy, accounts, &net, volume)) {
            syslog(LOG_ERR, "could not prepare isolated SFTP directories: %m");
            _exit(1);
        }
        close(volume);
        char *const check[] = {SSHD, "-t", "-f", CONFIG, NULL};
        char ack;
        if (run(check, -1) || write(ready[1], "1", 1) != 1 || read(go[0], &ack, 1) != 1) _exit(1);
        execl(SSHD, SSHD, "-D", "-f", CONFIG, (char *)NULL);
        _exit(127);
    }
    close(volume); close(ready[1]); close(go[0]);
    char ack;
    char source[64];
    snprintf(source, sizeof(source), "/proc/%d/ns/mnt", (int)child);
    bool prepared = child > 0 && read(ready[0], &ack, 1) == 1;
    bool pinned_ns = prepared && !mount(source, NS, NULL, MS_BIND, NULL);
    if (prepared && !pinned_ns) syslog(LOG_ERR, "could not pin SFTP mount namespace: %m");
    close(ready[0]);
    bool sent = pinned_ns && write(go[1], "1", 1) == 1;
    close(go[1]);
    if (sent) {
        for (unsigned i = 0; i < 80; ++i) {
            if (owned_listener() == child) return true;
            if (waitpid(child, NULL, WNOHANG) == child) break;
            nanosleep(&(const struct timespec){0, 50000000}, NULL);
        }
    }
    if (pinned_ns) {
        syslog(LOG_ERR, "SFTP listener did not become ready");
        stop_service();
    }
    else {
        if (child > 0) {
            kill(child, SIGKILL);
            waitpid(child, NULL, 0);
        }
        unlink(NS);
    }
    return false;
}

static bool references_current(const struct policy *policy, json_t *accounts, const struct policy *previous)
{
    json_t *users = json_object_get(accounts, "users"), *groups = json_object_get(accounts, "groups");
    for (size_t i = 0; i < policy->count; ++i) {
        if (indexed(users, "uid", policy->uids[i])) continue;
        size_t j = 0;
        while (j < previous->count && previous->uids[j] != policy->uids[i]) ++j;
        if (j == previous->count) return false;
    }
    for (size_t i = 0; i < policy->share_count; ++i) {
        const struct share_entry *share = &policy->shares[i];
        for (size_t g = 0; g < share->group_count; ++g) {
            if (indexed(groups, "gid", share->groups[g].gid)) continue;
            bool retained = false;
            for (size_t j = 0; j < previous->share_count; ++j) {
                const struct share_entry *prior = &previous->shares[j];
                if (strcmp(share->name, prior->name) || strcmp(share->directory, prior->directory)) continue;
                for (size_t k = 0; k < prior->group_count; ++k)
                    if (share->groups[g].gid == prior->groups[k].gid &&
                        share->groups[g].permission == prior->groups[k].permission) retained = true;
            }
            if (!retained) return false;
        }
    }
    return true;
}

static bool directories_exist(const struct policy *policy, int fd)
{
    for (size_t i = 0; i < policy->share_count; ++i) {
        const char *path = policy->shares[i].directory;
        int target = pinned(fd, *path ? path : ".", 0x08 | 0x01);
        if (target < 0) return false;
        close(target);
    }
    return true;
}

static int report(json_t *raw, const struct policy *policy, json_t *accounts, const char *rev)
{
    json_auto_t *result = json_array();
    if (!result) return 4;
    size_t i;
    json_t *user;
    json_array_foreach(json_object_get(accounts, "users"), i, user) {
        unsigned uid;
        const char *name = string(user, "name");
        if (!account_name(name) || !extract_id(json_object_get(user, "uid"), MIN_NATIVE_UID, MAX_NATIVE_UID, &uid))
            continue;
        bool enabled = false;
        for (size_t j = 0; j < policy->count; ++j) if (policy->uids[j] == uid) enabled = true;
        if (json_array_append_new(result, json_pack("{s:s,s:i,s:b,s:b}", "name", name,
                                  "uid", uid, "enabled", enabled, "locked",
                                  !json_is_true(json_object_get(user, "password_configured"))))) return 4;
    }
    int volume = data_volume();
    bool available = volume >= 0 && json_is_true(json_object_get(accounts, "published"));
    if (volume >= 0) close(volume);
    struct network net = {0};
    network_address(&net);
    struct endpoint active;
    bool listening = active_endpoint(&active);
    json_t *groups = json_object_get(accounts, "groups");
    json_auto_t *empty = groups ? NULL : json_array();
    json_auto_t *out = json_pack("{s:b,s:s,s:b,s:b,s:b,s:s,s:i,s:o,s:s,s:O,s:O,s:O}",
                                  "supported", true, "revision", rev, "enabled", policy->enabled,
                                  "active", listening, "available", available,
                                  "address", listening ? active.address : net.address, "port", policy->port,
                                  "active_port", listening ? json_integer(active.port) : json_null(),
                                  "authentication", "password",
                                  "accounts", result, "groups", groups ? groups : empty,
                                  "shares", json_object_get(raw, "shares"));
    return out && !json_dumpf(out, stdout, JSON_COMPACT) && fputc('\n', stdout) != EOF ? 0 : 4;
}

int main(int argc, char **argv)
{
    if (geteuid() || argc < 2) return reply_error("invalid_action", 2);
    umask(077);
    signal(SIGPIPE, SIG_IGN);
    openlog("revival-sftp", LOG_PID, LOG_DAEMON);
    const char *action = argv[1];
    bool resume = !strcmp(action, "resume-account");
    bool reserve = !strcmp(action, "port-reserved");
    if (argc != (resume || reserve ? 3 : 2)) return reply_error("invalid_action", 2);
    if (!strcmp(action, "config-active")) {
        struct stat st;
        if (!namespace_pin(&st)) return 3;
        puts("running");
        return 0;
    }
    if (!strcmp(action, "stop")) {
        int gate = lifecycle();
        return gate >= 0 && stop_service() ? 0 : reply_error("stop_unconfirmed", 4);
    }
    bool view = !strcmp(action, "get"), save = !strcmp(action, "save");
    if (!view && !save && !resume && !reserve && strcmp(action, "start"))
        return reply_error("invalid_action", 2);
    if (access(SSHD, X_OK) || access(KEYGEN, X_OK)) {
        if (view) { puts("{\"supported\":false}"); return 0; }
        if (reserve) return 1;
        return !save ? 0 : reply_error("sftp_unavailable", 4);
    }
    int state = state_open(save);
    if (state < 0) {
        if (view) { puts("{\"supported\":false}"); return 0; }
        if (reserve) return 4;
        return !save ? 0 : reply_error("state_unavailable", 4);
    }
    if (resume) {
        int inherited = account_state_delegate(state, argv[2]);
        if (inherited < 0 || fcntl(inherited, F_SETFD, FD_CLOEXEC))
            return reply_error("state_unavailable", 4);
    } else if (!view && !save && !reserve && flock(state, LOCK_SH | LOCK_NB)) {
        return reply_error("sftp_busy", 3);
    }
    json_auto_t *raw = read_record(state, STATE_FILE);
    bool policy_present = !json_is_null(raw);
    if (!policy_present)
        raw = json_pack("{s:b,s:[],s:[]}", "enabled", false, "accounts", "shares");
    json_auto_t *metadata = read_record(state, PORT_FILE);
    struct policy prior;
    if (!parse_policy(raw, false, &prior) || !configured_port(metadata, raw, &prior.port))
        return reply_error("invalid_sftp_policy", 4);
    if (reserve) {
        size_t length = strspn(argv[2], "0123456789");
        if (length < 4 || length > 5 || argv[2][length]) return 2;
        unsigned requested = (unsigned)atoi(argv[2]);
        /* A rollback image uses the default even when the new sidecar selects another port. */
        return prior.enabled && (prior.port == requested || requested == SFTP_PORT) ? 0 : 1;
    }
    if (!view && !save && !prior.enabled) return 0;
    int gate = view ? -1 : lifecycle();
    if (!view && gate < 0) return reply_error("sftp_busy", 3);
    json_auto_t *accounts = capture(ACCOUNT_TOOL, "get");
    char rev[65];
    if (!revision(raw, accounts, prior.port, rev)) return reply_error("revision_unavailable", 4);
    if (view) return report(raw, &prior, accounts, rev);
    int transition = open(RUN "/revival-raid-startup.lock",
                          O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (transition < 0 || !regular(transition, 0600) || flock(transition, LOCK_SH | LOCK_NB))
        return reply_error("sftp_busy", 3);
    if (!save)
        return start_service(&prior, accounts, state, false) ? 0 : reply_error("sftp_unavailable", 4);

    int management = open(RUN "/revival-management-transition.lock",
                          O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (management < 0 || !regular(management, 0600) || flock(management, LOCK_EX | LOCK_NB))
        return reply_error("sftp_busy", 3);
    char body[LIMIT+1];
    size_t size = fread(body, 1, sizeof(body), stdin);
    json_auto_t *input = !ferror(stdin) && size <= LIMIT ?
                         json_loadb(body, size, JSON_REJECT_DUPLICATES, NULL) : NULL;
    const char *expected = string(input, "revision");
    struct policy desired;
    if (!expected || strlen(expected) != 64 || !parse_policy(input, true, &desired))
        return reply_error("invalid_sftp_policy", 2);
    if (strcmp(expected, rev)) return reply_error("stale_revision", 3);
    desired.port = prior.port;
    json_t *port = json_object_get(input, "port");
    if (port && !extract_id(port, 1024, 65535, &desired.port))
        return reply_error("invalid_sftp_port", 2);
    if (!references_current(&desired, accounts, &prior)) return reply_error("unknown_account_or_group", 2);
    json_object_del(input, "revision");
    json_object_del(input, "port");
    int volume = data_volume();
    bool valid = !desired.enabled ||
        (volume >= 0 && json_is_true(json_object_get(accounts, "published")) &&
         directories_exist(&desired, volume) && eligible(&desired, accounts));
    if (volume >= 0) close(volume);
    if (!valid) return reply_error("sftp_requires_volume_and_account", 2);
    struct network net;
    bool on_lan = network_address(&net);
    if (desired.enabled || desired.port != prior.port) {
        const char *conflict = port_conflict(desired.port, on_lan ? net.address : NULL);
        if (conflict) return reply_error(conflict, !strcmp(conflict, "sftp_port_check_unavailable") ? 4 : 3);
    }
    struct endpoint active;
    bool was_running = owned_listener() > 0;
    bool matches = desired.enabled ? active_endpoint(&active) && active.port == desired.port : !was_running;
    if (json_equal(input, raw) && desired.port == prior.port && matches)
        return report(raw, &prior, accounts, rev);

    if (!stop_service()) return reply_error("stop_unconfirmed", 4);
    /* Keep last-known-good state until the new listener and jails are ready. */
    if (!start_service(&desired, accounts, state, true)) {
        const char *conflict = desired.enabled && on_lan ? port_conflict(desired.port, net.address) : NULL;
        if (was_running && !start_service(&prior, accounts, state, true))
            return reply_error("sftp_previous_restart_failed", 4);
        if (conflict) return reply_error(conflict, !strcmp(conflict, "sftp_port_check_unavailable") ? 4 : 3);
        return reply_error("sftp_start_failed", 4);
    }
    if (!save_policy(state, raw, input, metadata, prior.port, desired.port)) {
        bool reverted = stop_service() && store(state, STATE_FILE, policy_present ? raw : json_null()) &&
                        store(state, PORT_FILE, metadata) &&
                        (!was_running || start_service(&prior, accounts, state, true));
        return reply_error(reverted ? "sftp_save_failed" : "sftp_restore_failed", 4);
    }
    if (!revision(input, accounts, desired.port, rev)) return reply_error("revision_unavailable", 4);
    return report(input, &desired, accounts, rev);
}
