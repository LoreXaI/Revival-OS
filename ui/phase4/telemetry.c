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

int main(int argc, char **argv)
{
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
