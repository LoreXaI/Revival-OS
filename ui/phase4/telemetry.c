/* Unprivileged, bounded Linux telemetry. Paths come only from procfs/sysfs. */
#define _GNU_SOURCE

#include <ctype.h>
#include <dirent.h>
#include <grp.h>
#include <limits.h>
#include <math.h>
#include <mntent.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/statvfs.h>
#include <sys/utsname.h>
#include <unistd.h>

enum { MAX_ITEMS = 64, VALUE_SIZE = 256 };
typedef unsigned long long u64;

static bool item_name(const char *name)
{
    unsigned char c;
    if (!name[0] || !strcmp(name, ".") || !strcmp(name, ".."))
        return false;
    while ((c = (unsigned char)*name++))
        if (!(isalnum(c) || c == '_' || c == '-' || c == '.'))
            return false;
    return true;
}

static void json_string(const char *value)
{
    if (value == NULL) {
        fputs("null", stdout);
        return;
    }
    putchar('"');
    for (const unsigned char *p = (const unsigned char *)value; *p; ++p) {
        if (*p == '"' || *p == '\\')
            putchar('\\');
        if (*p < ' ' || *p >= 127)
            printf("\\u%04x", (unsigned int)*p);
        else
            putchar(*p);
    }
    putchar('"');
}

static bool read_line(const char *path, char *out, size_t capacity)
{
    FILE *file = fopen(path, "r");
    if (!file)
        return false;
    bool read = fgets(out, (int)capacity, file) != NULL;
    fclose(file);
    if (read) {
        size_t end = strlen(out);
        while (end && isspace((unsigned char)out[end - 1]))
            out[--end] = '\0';
    }
    return read;
}

static bool sys_value(const char *base, const char *name, const char *attribute, char value[VALUE_SIZE])
{
    char path[512];
    int length = snprintf(path, sizeof(path), "%s/%s/%s", base, name, attribute);
    return length > 0 && (size_t)length < sizeof(path) && read_line(path, value, VALUE_SIZE);
}

static void sys_string(const char *base, const char *name, const char *attribute)
{
    char value[VALUE_SIZE];
    json_string(sys_value(base, name, attribute, value) ? value : NULL);
}

static void sys_number(const char *base, const char *name, const char *attribute, u64 multiplier)
{
    char value[VALUE_SIZE], trailing;
    u64 number;
    if (sys_value(base, name, attribute, value) && value[0] != '-' &&
        sscanf(value, "%llu %c", &number, &trailing) == 1 && number <= ULLONG_MAX / multiplier)
        printf("%llu", number * multiplier);
    else
        fputs("null", stdout);
}

static void meminfo(void)
{
    const char *names[] = {"MemTotal", "MemAvailable", "MemFree", "SwapTotal", "SwapFree"};
    const char *fields[] = {"total_bytes", "available_bytes", "free_bytes", "swap_total_bytes", "swap_free_bytes"};
    u64 values[5] = {0};
    bool present[5] = {false};
    FILE *file = fopen("/proc/meminfo", "r");
    if (file) {
        char line[VALUE_SIZE], key[64], unit[4];
        u64 kib;
        for (int n = 0; n < 256 && fgets(line, sizeof(line), file); ++n) {
            if (sscanf(line, "%63[^:]: %llu %3s", key, &kib, unit) != 3 ||
                strcmp(unit, "kB") || kib > ULLONG_MAX / 1024)
                continue;
            for (size_t i = 0; i < 5; ++i) {
                if (!strcmp(key, names[i])) {
                    values[i] = kib * 1024;
                    present[i] = true;
                    break;
                }
            }
        }
        fclose(file);
    }
    fputs("\"memory\":{", stdout);
    for (size_t i = 0; i < 5; ++i) {
        printf("%s\"%s\":", i ? "," : "", fields[i]);
        if (present[i])
            printf("%llu", values[i]);
        else
            fputs("null", stdout);
    }
    putchar('}');
}

static void uptime(void)
{
    char line[VALUE_SIZE];
    double seconds;
    fputs("\"uptime_seconds\":", stdout);
    if (read_line("/proc/uptime", line, sizeof(line)) &&
        sscanf(line, "%lf", &seconds) == 1 && isfinite(seconds) && seconds >= 0)
        printf("%.2f", seconds);
    else
        fputs("null", stdout);
}

static void load_average(void)
{
    char line[VALUE_SIZE];
    double a, b, c;
    fputs("\"load\":", stdout);
    if (read_line("/proc/loadavg", line, sizeof(line)) &&
        sscanf(line, "%lf %lf %lf", &a, &b, &c) == 3 &&
        isfinite(a) && isfinite(b) && isfinite(c) && a >= 0 && b >= 0 && c >= 0)
        printf("[%.2f,%.2f,%.2f]", a, b, c);
    else
        fputs("null", stdout);
}

static void cpu_ticks(void)
{
    char line[VALUE_SIZE];
    u64 user, nice, system, idle, wait, irq, softirq, steal;
    fputs("\"cpu\":", stdout);
    if (read_line("/proc/stat", line, sizeof(line)) && !strncmp(line, "cpu ", 4) &&
        sscanf(line + 4, "%llu %llu %llu %llu %llu %llu %llu %llu",
               &user, &nice, &system, &idle, &wait, &irq, &softirq, &steal) == 8) {
        u64 busy = user + nice + system + irq + softirq + steal;
        printf("{\"busy_ticks\":%llu,\"total_ticks\":%llu}", busy, busy + idle + wait);
    } else {
        fputs("null", stdout);
    }
}

static void raids(void)
{
    char line[VALUE_SIZE], name[80], delimiter[2];
    int emitted = 0;
    fputs("\"raid\":", stdout);
    FILE *file = fopen("/proc/mdstat", "r");
    if (!file) {
        fputs("null", stdout);
        return;
    }
    putchar('[');
    for (int n = 0; n < 512 && emitted < MAX_ITEMS && fgets(line, sizeof(line), file); ++n) {
        if (strncmp(line, "md", 2) || sscanf(line, "%79s %1s", name, delimiter) != 2 ||
            strcmp(delimiter, ":") || !item_name(name))
            continue;
        printf("%s{\"name\":", emitted++ ? "," : "");
        json_string(name);
        fputs(",\"level\":", stdout);
        sys_string("/sys/block", name, "md/level");
        fputs(",\"state\":", stdout);
        sys_string("/sys/block", name, "md/array_state");
        fputs(",\"members\":", stdout);
        sys_number("/sys/block", name, "md/raid_disks", 1);
        fputs(",\"degraded\":", stdout);
        sys_number("/sys/block", name, "md/degraded", 1);
        putchar('}');
    }
    fclose(file);
    putchar(']');
}

static void disk_item(const char *name)
{
    fputs("\"name\":", stdout);
    json_string(name);
    fputs(",\"model\":", stdout);
    sys_string("/sys/block", name, "device/model");
    fputs(",\"capacity_bytes\":", stdout);
    sys_number("/sys/block", name, "size", 512);
    fputs(",\"rotational\":", stdout);
    sys_number("/sys/block", name, "queue/rotational", 1);
}

static void print_capacity(u64 blocks, u64 block_size)
{
    if (block_size && blocks <= ULLONG_MAX / block_size)
        printf("%llu", blocks * block_size);
    else
        fputs("null", stdout);
}

static void mounted_filesystems(void)
{
    static const char *const targets[] = { "/", "/srv/revival/data" };
    struct {
        char source[VALUE_SIZE];
        char type[VALUE_SIZE];
        bool present;
        bool readonly;
        bool no_recovery;
    } samples[2] = {0};
    FILE *file = setmntent("/proc/self/mounts", "r");
    fputs("\"mounts\":", stdout);
    if (!file) {
        fputs("null", stdout);
        return;
    }
    char line[4096];
    struct mntent entry;
    for (unsigned int n = 0; n < 4096 && getmntent_r(file, &entry, line, sizeof(line)); ++n) {
        for (size_t i = 0; i < sizeof(targets) / sizeof(targets[0]); ++i) {
            if (strcmp(entry.mnt_dir, targets[i]))
                continue;
            snprintf(samples[i].source, sizeof(samples[i].source), "%s", entry.mnt_fsname);
            snprintf(samples[i].type, sizeof(samples[i].type), "%s", entry.mnt_type);
            samples[i].present = true;
            samples[i].readonly = hasmntopt(&entry, "ro") != NULL;
            samples[i].no_recovery = hasmntopt(&entry, "noload") || hasmntopt(&entry, "norecovery");
        }
    }
    endmntent(file);

    bool first = true;
    putchar('[');
    for (size_t i = 0; i < sizeof(targets) / sizeof(targets[0]); ++i) {
        if (!samples[i].present)
            continue;
        printf("%s{\"name\":", first ? "" : ",");
        first = false;
        json_string(targets[i]);
        fputs(",\"source\":", stdout);
        json_string(samples[i].source);
        fputs(",\"type\":", stdout);
        const char *type = samples[i].type;
        json_string(type);
        bool ext4 = !strcmp(type, "ext4");
        printf(",\"readonly\":%s,\"journal_replay_disabled\":%s",
               samples[i].readonly ? "true" : "false",
               ext4 ? (samples[i].no_recovery ? "true" : "false") : "null");

        struct statvfs usage;
        bool local = ext4 || !strcmp(type, "tmpfs") || !strcmp(type, "rootfs");
        bool capacity = local && statvfs(targets[i], &usage) == 0 && usage.f_blocks;
        fputs(",\"total_bytes\":", stdout);
        print_capacity(capacity ? usage.f_blocks : 0, capacity ? usage.f_frsize : 0);
        fputs(",\"available_bytes\":", stdout);
        print_capacity(capacity ? usage.f_bavail : 0, capacity ? usage.f_frsize : 0);
        putchar('}');
    }
    putchar(']');
}

static void interface_item(const char *name)
{
    fputs("\"name\":", stdout);
    json_string(name);
    fputs(",\"state\":", stdout);
    sys_string("/sys/class/net", name, "operstate");
    fputs(",\"rx_bytes\":", stdout);
    sys_number("/sys/class/net", name, "statistics/rx_bytes", 1);
    fputs(",\"tx_bytes\":", stdout);
    sys_number("/sys/class/net", name, "statistics/tx_bytes", 1);
}

static void sensor_temperature(const char *base, const char *name, const char *attribute)
{
    char value[VALUE_SIZE], trailing;
    long long temperature;
    fputs(",\"temperature_millicelsius\":", stdout);
    if (sys_value(base, name, attribute, value) &&
        sscanf(value, "%lld %c", &temperature, &trailing) == 1)
        printf("%lld", temperature);
    else
        fputs("null", stdout);
}

static void hwmon_item(const char *name)
{
    fputs("\"name\":", stdout);
    json_string(name);
    fputs(",\"label\":", stdout);
    sys_string("/sys/class/hwmon", name, "name");
    fputs(",\"fan_rpm\":", stdout);
    sys_number("/sys/class/hwmon", name, "fan1_input", 1);
    sensor_temperature("/sys/class/hwmon", name, "temp1_input");
}

static void zone_item(const char *name)
{
    fputs("\"name\":", stdout);
    json_string(name);
    fputs(",\"label\":", stdout);
    sys_string("/sys/class/thermal", name, "type");
    fputs(",\"fan_rpm\":null", stdout);
    sensor_temperature("/sys/class/thermal", name, "temp");
}

static bool is_zone(const char *name)
{
    return !strncmp(name, "thermal_zone", sizeof("thermal_zone") - 1);
}

static bool is_disk(const char *name)
{
    return !strncmp(name, "sd", 2) || !strncmp(name, "vd", 2) ||
           !strncmp(name, "nvme", 4) || !strncmp(name, "mmcblk", 6);
}

static void list_items(DIR *directory, bool (*accept)(const char *),
                       void (*item)(const char *), unsigned int *emitted)
{
    struct dirent *entry;
    unsigned int visited = 0;
    while (visited++ < 4096 && *emitted < MAX_ITEMS && (entry = readdir(directory))) {
        if (!item_name(entry->d_name) || (accept && !accept(entry->d_name)))
            continue;
        printf("%s{", (*emitted)++ ? "," : "");
        item(entry->d_name);
        putchar('}');
    }
    closedir(directory);
}

static void directory_list(const char *field, const char *path, bool (*accept)(const char *),
                           void (*item)(const char *))
{
    printf("\"%s\":", field);
    DIR *directory = opendir(path);
    if (!directory) {
        fputs("null", stdout);
        return;
    }
    putchar('[');
    unsigned int emitted = 0;
    list_items(directory, accept, item, &emitted);
    putchar(']');
}

static void sensors(void)
{
    DIR *hwmon = opendir("/sys/class/hwmon");
    DIR *zones = opendir("/sys/class/thermal");
    fputs("\"sensors\":", stdout);
    if (!hwmon && !zones) {
        fputs("null", stdout);
        return;
    }
    putchar('[');
    unsigned int emitted = 0;
    if (zones)
        list_items(zones, is_zone, zone_item, &emitted);
    if (hwmon)
        list_items(hwmon, NULL, hwmon_item, &emitted);
    putchar(']');
}

/* Local CGI adapter. The caller still performs authorization and routing.
 * Never consult the environment for filesystem paths or command arguments. */
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>

enum { BODY_CAP = 1024 * 1024, CACHE_CAP = 24576 };

static int cache_dir(const char *path)
{
    int fd = open(path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    struct stat s;
    if (fd >= 0 && (fstat(fd, &s) || s.st_uid || (s.st_mode & 07777) != 0755)) {
        close(fd);
        return -1;
    }
    return fd;
}

static bool public_cache(const struct stat *s, size_t limit)
{
    return S_ISREG(s->st_mode) && !s->st_uid && s->st_nlink == 1 &&
           (s->st_mode & 07777) == 0644 && s->st_size >= 0 &&
           (uintmax_t)s->st_size <= limit;
}

/* Producers publish by rename. Bind the read and metadata to one inode.
 * A disappearance or publication race makes only this field unavailable. */
static bool cache_read(int dir, const char *name, char *out, size_t limit)
{
    struct stat first, opened, last;
    if (dir < 0 || fstatat(dir, name, &first, AT_SYMLINK_NOFOLLOW) ||
        !public_cache(&first, limit))
        return false;
    int fd = openat(dir, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return false;
    bool ok = false;
    size_t n = 0;
    if (fstat(fd, &opened) || !public_cache(&opened, limit) ||
        first.st_dev != opened.st_dev || first.st_ino != opened.st_ino)
        goto done;
    while (n <= limit) {
        ssize_t got = read(fd, out + n, limit + 1 - n);
        if (!got)
            break;
        if (got < 0) {
            if (errno == EINTR)
                continue;
            goto done;
        }
        n += (size_t)got;
    }
    if (n > limit || memchr(out, '\0', n) || fstat(fd, &last) ||
        !public_cache(&last, limit) || (size_t)last.st_size != n ||
        opened.st_size != last.st_size)
        goto done;
    out[n] = '\0';
    ok = true;
done:
    close(fd);
    return ok;
}

static void snapshot(const char *field, const char *path, const char *file, size_t limit)
{
    char data[CACHE_CAP + 1];
    const char *value = "null";
    if (path && limit <= CACHE_CAP) {
        int dir = cache_dir(path);
        if (cache_read(dir, file, data, limit)) {
            size_t n = strlen(data);
            while (n && data[n - 1] == '\n')
                data[--n] = '\0';
            if (!strncmp(data, "{\"schema\":1,", 12) && data[n - 1] == '}')
                value = data;
        }
        /* A storage cooling request is not an actuator acknowledgement.
         * Reuse the public RAM directory. Missing never implies fan speed. */
        if (!strcmp(field, "storage_protection")) {
            char command[6];
            bool full = cache_read(dir, "cooling", command, sizeof(command)-1) &&
                        !strcmp(command, "full\n");
            printf(",\"storage_cooling_request\":%s", full ? "\"full\"" : "null");
        }
        if (dir >= 0)
            close(dir);
    }
    printf(",\"%s\":%s", field, value);
}

static bool allowed(const char *word, const char *const *list)
{
    for (; *list; ++list)
        if (!strcmp(word, *list))
            return true;
    return false;
}

/* Mirror storage-alert-cache.sh v2. The producer emits a single record.
 * The acknowledgment file holds the last 32 newline-terminated IDs. */
static bool alert_json(int dir)
{
    static const char *const severities[] = {"info", "warning", "error", NULL};
    static const char *const codes[] = {
        "smart-warning", "smart-failure", "disk-degrading", "raid-degraded",
        "raid-bbl", "raid-bbl-overlap", "raid-bbl-unknown",
        "raid-rebuild", "space-low", "volume-full", "filesystem-unavailable",
        "heat", "fan-fault", "protective-shutdown", "sata-errors",
        "scsi-timeouts", "ext4-errors", NULL
    };
    char record[257], seen[32 * 33 + 1], line[VALUE_SIZE];
    if (!cache_read(dir, "active-alert", record, sizeof(record) - 1))
        return false;
    char *end = strchr(record, '\n');
    if (!end || end[1])
        return false;
    *end = '\0';
    char *save = NULL, *word[6];
    for (size_t i = 0; i < 6; ++i) {
        word[i] = strtok_r(i ? NULL : record, " ", &save);
        if (!word[i])
            return false;
    }
    const char *stamp = word[1], *severity = word[2], *code = word[3];
    const char *bay = word[4], *id = word[5];
    if (strtok_r(NULL, " ", &save) || strcmp(word[0], "v2") ||
        strlen(stamp) > 12 || stamp[strspn(stamp, "0123456789")] ||
        (stamp[0] == '0' && stamp[1]) || !allowed(severity, severities) ||
        !allowed(code, codes) || bay[1] || !strchr("1234-", *bay) ||
        strlen(id) != 32 || strspn(id, "0123456789abcdef") != 32 ||
        !read_line("/proc/uptime", line, sizeof(line)))
        return false;
    size_t len = strspn(line, "0123456789");
    if (!len || len > 19 || line[len] != '.')
        return false;
    line[len] = '\0';
    u64 now = strtoull(line, NULL, 10), then = strtoull(stamp, NULL, 10);
    if (then > now || (strcmp(severity, "error") && now - then > 330))
        return false;
    bool ack = false;
    if (cache_read(dir, "alert-acknowledged", seen, sizeof(seen) - 1)) {
        for (char *p = seen; (end = strchr(p, '\n')); p = end + 1) {
            if (end - p == 32 && !memcmp(p, id, 32)) {
                ack = true;
                break;
            }
        }
    }
    printf("{\"id\":\"%s\",\"severity\":\"%s\",\"code\":\"%s\",\"bay\":%s,\"acknowledged\":%s}",
           id, severity, code, *bay == '-' ? "null" : bay, ack ? "true" : "false");
    return true;
}

static void release_label(void)
{
    const char *path = "/etc/revival/release";
    struct stat s;
    char buf[49];
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    ssize_t n = -1;
    if (fd >= 0) {
        if (!fstat(fd, &s) && S_ISREG(s.st_mode))
            n = read(fd, buf, sizeof(buf));
        close(fd);
    }
    char *end = n > 0 ? memchr(buf, '\n', (size_t)n) : NULL;
    if (end && end != buf && !memchr(buf, 0, (size_t)(end - buf))) {
        *end = '\0';
        if (!buf[strspn(buf, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-")]) {
            json_string(buf);
            return;
        }
    }
    fputs("null", stdout);
}

static int sample(void);

/* The original CGI used timeout -s TERM -k 1 3. Keep the sampler isolated.
 * Await this child only, with an absolute deadline immune to interruptions. */
static bool wait_for(pid_t child, const sigset_t *set, int seconds, int *status)
{
    struct timespec deadline, now;
    if (clock_gettime(CLOCK_MONOTONIC, &deadline))
        return false;
    deadline.tv_sec += seconds;
    for (;;) {
        pid_t rc = waitpid(child, status, WNOHANG);
        if (rc == child)
            return true;
        if ((rc < 0 && errno != EINTR) || clock_gettime(CLOCK_MONOTONIC, &now))
            return false;
        struct timespec left = { deadline.tv_sec - now.tv_sec, deadline.tv_nsec - now.tv_nsec };
        if (left.tv_nsec < 0) {
            left.tv_nsec += 1000000000;
            --left.tv_sec;
        }
        if (left.tv_sec < 0)
            return false;
        if (sigtimedwait(set, NULL, &left) < 0 && errno != EINTR)
            return false;
    }
}

static bool collect(char *body)
{
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGCHLD);
    if (signal(SIGCHLD, SIG_DFL) == SIG_ERR || sigprocmask(SIG_BLOCK, &set, NULL))
        return false;
    pid_t parent = getpid(), child = fork();
    if (child < 0)
        return false;
    if (!child) {
        close(STDOUT_FILENO);
        sigemptyset(&set);
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != parent ||
            signal(SIGTERM, SIG_DFL) == SIG_ERR || sigprocmask(SIG_SETMASK, &set, NULL))
            _exit(1);
        stdout = fmemopen(body, BODY_CAP, "w");
        if (!stdout || sample() || fclose(stdout))
            _exit(1);
        _exit(0);
    }
    int status;
    if (!wait_for(child, &set, 3, &status)) {
        kill(child, SIGTERM);
        if (!wait_for(child, &set, 1, &status)) {
            kill(child, SIGKILL);
            while (waitpid(child, NULL, 0) < 0 && errno == EINTR) {}
        }
        return false;
    }
    if (!WIFEXITED(status) || WEXITSTATUS(status))
        return false;
    size_t n = strnlen(body, BODY_CAP);
    return n >= 3 && n < BODY_CAP && body[0] == '{' && body[n - 2] == '}' &&
           body[n - 1] == '\n';
}

static int cgi(void)
{
    const char *method = getenv("REQUEST_METHOD"), *query = getenv("QUERY_STRING");
    const char *status = "503 Service Unavailable";
    if (!method || strcmp(method, "GET")) {
        status = "405 Method Not Allowed";
    } else if (getuid() != 0 && geteuid() != 0) {
        char *body = mmap(NULL, BODY_CAP, PROT_READ | PROT_WRITE,
                          MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        if (body != MAP_FAILED) {
            if (collect(body)) {
                const char *maintenance = "/run/revival-storage-maintenance";
                const char *events = "/run/revival-storage-events";
                fputs("Content-Type: application/json; charset=utf-8\r\n\r\n"
                      "{\"runtime\":\"native\",\"release\":", stdout);
                release_label();
                snapshot("storage_health", "/run/revival-storage-health", "status.json", 24576);
                snapshot("storage_maintenance", maintenance, "status.json", 16384);
                snapshot("storage_workload", query && !strcmp(query, "workload=1") ?
                         maintenance : NULL, "workload.json", 2048);
                snapshot("storage_events", events, "status.json", 8192);
                snapshot("smart_trends", "/run/revival-smart-trends", "status.json", 8192);
                snapshot("storage_protection", "/run/revival-storage-protection", "status.json", 8192);
                fputs(",\"storage_alert\":", stdout);
                int dir = access("/usr/lib/revival/storage-alert-cache.sh", R_OK) == 0 ?
                          cache_dir(events) : -1;
                if (dir < 0 || !alert_json(dir))
                    fputs("null", stdout);
                if (dir >= 0)
                    close(dir);
                printf(",%s", body + 1);
                munmap(body, BODY_CAP);
                return fflush(stdout) == 0 && !ferror(stdout) ? EXIT_SUCCESS : EXIT_FAILURE;
            }
            munmap(body, BODY_CAP);
        }
    }
    printf("Status: %s\r\nContent-Type: application/json\r\n\r\n"
           "{\"error\":\"Telemetry unavailable\"}\n", status);
    return fflush(stdout) == 0 && !ferror(stdout) ? EXIT_SUCCESS : EXIT_FAILURE;
}

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "--cgi"))
        return cgi();
    if (argc == 2 && !strcmp(argv[1], "--unprivileged")) {
        if (geteuid() == 0 &&
            (setgroups(0, NULL) || setresgid(65534, 65534, 65534) ||
             setresuid(65534, 65534, 65534))) {
            perror("drop privileges");
            return EXIT_FAILURE;
        }
    } else if (argc != 1) {
        fputs("Unknown telemetry arguments.\n", stderr);
        return EXIT_FAILURE;
    }
    if (geteuid() == 0) {
        fputs("Run without root privileges.\n", stderr);
        return EXIT_FAILURE;
    }
    return sample();
}

static int sample(void)
{
    struct utsname kernel;
    bool known = uname(&kernel) == 0;
    fputs("{\"schema\":1,\"mode\":\"read-only\",\"kernel\":", stdout);
    json_string(known ? kernel.release : NULL);
    fputs(",\"machine\":", stdout);
    json_string(known ? kernel.machine : NULL);
    putchar(',');
    uptime();
    putchar(',');
    load_average();
    putchar(',');
    cpu_ticks();
    putchar(',');
    meminfo();
    putchar(',');
    raids();
    putchar(',');
    directory_list("disks", "/sys/block", is_disk, disk_item);
    putchar(',');
    mounted_filesystems();
    putchar(',');
    directory_list("network", "/sys/class/net", NULL, interface_item);
    putchar(',');
    sensors();
    puts("}");
    return fflush(stdout) == 0 && !ferror(stdout) ? EXIT_SUCCESS : EXIT_FAILURE;
}
