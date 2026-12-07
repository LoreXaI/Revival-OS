#define _GNU_SOURCE

#include <dirent.h>
#include <inttypes.h>
#include <jansson.h>
#include <limits.h>
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "mountinfo.h"

#ifndef MEDIA_PROC
#define MEDIA_PROC "/proc"
#endif
#ifndef MEDIA_SYS
#define MEDIA_SYS "/sys"
#endif
#ifndef MEDIA_RUN
#define MEDIA_RUN "/run"
#endif
#define STATE_MOUNT "/var/lib/revival-state"
#define STORAGE_MAINTENANCE MEDIA_RUN "/revival-storage-maintenance"
#define STORAGE_HEALTH MEDIA_RUN "/revival-storage-health"
#define MAX_VOLUMES 8
#define MAX_BLOCK_DEVICES 64
#define MAX_STACK_DEPTH 8
#define MAX_POWER_AGE 75
#define MIN_MEMORY_KIB (64 * 1024)

struct volume {
    const char *path;
    char mountpoint[PATH_MAX];
    char device[32];
    char filesystem[32];
    unsigned long id;
    bool conflict;
};

struct power_sample {
    char name[64];
    char state[24];
    uint64_t sequence;
};

struct block_info {
    json_t *disks;
    json_t *arrays;
    char observed[MAX_BLOCK_DEVICES][64];
    size_t count;
    bool rotating;
    bool solid_state;
    bool standby;
    bool power_unknown;
    bool incomplete;
    bool io_busy;
    bool degraded;
    bool rebuilding;
};

static bool under(const char *path, const char *base)
{
    size_t length = strlen(base);
    return !strcmp(base, "/") || (!strncmp(path, base, length) &&
            (path[length] == '/' || path[length] == '\0'));
}

static bool safe_path(const char *path)
{
    size_t length = strlen(path);
    if (length < 2 || length >= PATH_MAX || path[0] != '/' || path[length - 1] == '/' ||
        strpbrk(path, "\r\n\t") || under(path, STATE_MOUNT) || under(path, "/proc") ||
        under(path, "/sys") || under(path, "/run") || under(path, "/dev"))
        return false;
    while (*path) {
        const char *component = ++path;
        size_t bytes = strcspn(component, "/");
        if (!bytes || (bytes == 1 && component[0] == '.') ||
            (bytes == 2 && component[0] == '.' && component[1] == '.'))
            return false;
        path += bytes;
    }
    return true;
}

static bool resolve_volumes(struct volume *volumes, size_t count)
{
    FILE *input = fopen(MEDIA_PROC "/self/mountinfo", "re");
    if (!input)
        return false;
    char *line = NULL;
    size_t capacity = 0;
    char root_device[32] = "", state_device[32] = "";
    while (getline(&line, &capacity, input) >= 0) {
        char *save;
        char *id = strtok_r(line, " ", &save);
        char *parent = strtok_r(NULL, " ", &save);
        char *device = strtok_r(NULL, " ", &save);
        char *root = strtok_r(NULL, " ", &save);
        char *mountpoint = strtok_r(NULL, " ", &save);
        if (!id || !parent || !device || !root || !mountpoint)
            continue;
        char *delimiter = strstr(save, " - ");
        char *filesystem = delimiter ? strtok_r(delimiter + 3, " ", &save) : NULL;
        unsigned major, minor;
        char extra, *end;
        unsigned long mount_id = strtoul(id, &end, 10);
        if (!filesystem || strlen(filesystem) >= sizeof(volumes[0].filesystem) ||
            sscanf(device, "%u:%u%c", &major, &minor, &extra) != 2 || !mount_id || *end)
            continue;
        decode_mountpoint(mountpoint);
        if (!strcmp(mountpoint, "/"))
            snprintf(root_device, sizeof(root_device), "%s", device);
        if (!strcmp(mountpoint, STATE_MOUNT))
            snprintf(state_device, sizeof(state_device), "%s", device);
        size_t length = strlen(mountpoint);
        if (!length || length >= sizeof(volumes[0].mountpoint))
            continue;
        for (size_t i = 0; i < count; ++i) {
            struct volume *volume = &volumes[i];
            size_t previous = strlen(volume->mountpoint);
            if (previous > length || !under(volume->path, mountpoint))
                continue;
            if (previous == length) {
                volume->conflict = true;
                continue;
            }
            strcpy(volume->mountpoint, mountpoint);
            snprintf(volume->device, sizeof(volume->device), "%u:%u", major, minor);
            strcpy(volume->filesystem, filesystem);
            volume->id = mount_id;
            volume->conflict = false;
        }
    }
    bool valid = !ferror(input);
    free(line);
    fclose(input);
    for (size_t i = 0; valid && i < count; ++i) {
        const struct volume *volume = &volumes[i];
        valid = volume->id && !volume->conflict && safe_path(volume->mountpoint) &&
                strcmp(volume->device, root_device) && strcmp(volume->device, state_device);
    }
    return valid;
}

static bool read_attribute(const char *device, const char *attribute, char *out, unsigned size)
{
    char path[PATH_MAX];
    int bytes = snprintf(path, sizeof(path), "%s/%s", device, attribute);
    if (bytes < 0 || bytes >= (int)sizeof(path))
        return false;
    FILE *file = fopen(path, "re");
    if (!file)
        return false;
    bool read = fgets(out, (int)size, file) != NULL;
    fclose(file);
    if (read)
        out[strcspn(out, "\r\n")] = '\0';
    return read;
}

static json_int_t memory_available(void)
{
    FILE *input = fopen(MEDIA_PROC "/meminfo", "re");
    unsigned long value;
    char line[128];
    if (!input)
        return -1;
    while (fgets(line, sizeof(line), input)) {
        if (sscanf(line, "MemAvailable: %lu kB", &value) == 1) {
            fclose(input);
            return (json_int_t)value;
        }
    }
    fclose(input);
    return -1;
}

static double load_average(void)
{
    FILE *input = fopen(MEDIA_PROC "/loadavg", "re");
    double load = -1;
    if (input) {
        if (fscanf(input, "%lf", &load) != 1 || !isfinite(load))
            load = -1;
        fclose(input);
    }
    return load;
}

static size_t read_power_cache(struct power_sample *samples, size_t limit)
{
    FILE *clock = fopen(MEDIA_PROC "/uptime", "re");
    uint64_t now, stamp;
    if (!clock)
        return 0;
    bool valid = fscanf(clock, "%" SCNu64, &now) == 1;
    fclose(clock);
    if (!valid)
        return 0;
    FILE *cache = fopen(STORAGE_HEALTH "/thermal", "re");
    if (!cache)
        return 0;
    char line[256];
    size_t count = 0;
    if (fgets(line, sizeof(line), cache) && sscanf(line, "%" SCNu64, &stamp) == 1 &&
        now >= stamp && now - stamp <= MAX_POWER_AGE) {
        while (count < limit && fgets(line, sizeof(line), cache)) {
            struct power_sample *sample = &samples[count];
            unsigned int role;
            if (sscanf(line, "%u %63s %" SCNu64 " %23s", &role, sample->name,
                       &sample->sequence, sample->state) == 4 &&
                (!strcmp(sample->state, "standby") || !strcmp(sample->state, "host-suspended") ||
                 !strcmp(sample->state, "spinning")))
                ++count;
        }
    }
    fclose(cache);
    return count;
}

static const char *disk_power(const char *path, const char *name,
                              const struct power_sample *samples, size_t count)
{
    uint64_t sequence;
    char value[64];
    if (read_attribute(path, "device/power/runtime_status", value, sizeof(value)) &&
        (!strcmp(value, "suspended") || !strcmp(value, "suspending") || !strcmp(value, "resuming")))
        return "host-suspended";
    if (read_attribute(path, "diskseq", value, sizeof(value)) &&
        sscanf(value, "%" SCNu64, &sequence) == 1) {
        for (size_t i = 0; i < count; ++i) {
            if (sequence == samples[i].sequence && !strcmp(name, samples[i].name))
                return samples[i].state;
        }
    }
    return "unknown";
}

static json_int_t unsigned_attribute(const char *path, const char *attribute)
{
    char value[64], extra;
    unsigned long number;
    if (!read_attribute(path, attribute, value, sizeof(value)) ||
        sscanf(value, "%lu%c", &number, &extra) != 1)
        return -1;
    return (json_int_t)number;
}

static json_t *known_int(json_int_t value)
{
    return value < 0 ? json_null() : json_integer(value);
}

static json_int_t pending_io(const char *device)
{
    char value[512], *save;
    if (!read_attribute(device, "stat", value, sizeof(value)))
        return -1;
    char *field = strtok_r(value, " \t", &save);
    for (unsigned i = 1; field && i < 9; ++i)
        field = strtok_r(NULL, " \t", &save);
    unsigned long count;
    return field && sscanf(field, "%lu", &count) == 1 ? (json_int_t)count : -1;
}

static void collect_block(struct block_info *info, const char *device, unsigned depth,
                          const struct power_sample *samples, size_t count)
{
    char path[PATH_MAX], children[PATH_MAX], level[24], action[24];
    if (depth >= MAX_STACK_DEPTH || !realpath(device, path) ||
        !under(path, MEDIA_SYS) || !strrchr(path, '/')) {
        info->incomplete = true;
        return;
    }
    const char *name = strrchr(path, '/') + 1;
    if (info->count >= MAX_BLOCK_DEVICES || strlen(name) >= sizeof(info->observed[0])) {
        info->incomplete = true;
        return;
    }
    for (size_t i = 0; i < info->count; ++i)
        if (!strcmp(name, info->observed[i]))
            return;
    strcpy(info->observed[info->count++], name);

    json_int_t pending = pending_io(path);
    info->io_busy |= pending > 0;
    info->incomplete |= pending < 0;
    json_t *member_states = NULL;
    if (read_attribute(path, "md/level", level, sizeof(level))) {
        json_int_t degraded = unsigned_attribute(path, "md/degraded");
        json_int_t members = unsigned_attribute(path, "md/raid_disks");
        bool action_known = read_attribute(path, "md/sync_action", action, sizeof(action));
        info->degraded |= degraded > 0;
        info->rebuilding |= action_known && strcmp(action, "idle");
        member_states = json_array();
        json_array_append_new(info->arrays, json_pack("{s:s,s:s,s:o,s:o,s:o,s:o,s:O}",
            "device", name, "level", level, "degraded", known_int(degraded),
            "members", known_int(members), "sync_action", action_known ? json_string(action) : json_null(),
            "io_pending", known_int(pending), "member_states", member_states));
    }
    int bytes = snprintf(children, sizeof(children), "%s/slaves", path);
    DIR *slaves = bytes >= 0 && bytes < (int)sizeof(children) ? opendir(children) : NULL;
    bool stacked = false;
    if (slaves) {
        struct dirent *entry;
        while ((entry = readdir(slaves))) {
            if (entry->d_name[0] == '.')
                continue;
            char child[PATH_MAX];
            stacked = true;
            if (member_states) {
                char state[64], attribute[sizeof(entry->d_name) + 32];
                snprintf(attribute, sizeof(attribute), "md/dev-%s/state", entry->d_name);
                bool known = read_attribute(path, attribute, state, sizeof(state));
                snprintf(attribute, sizeof(attribute), "md/dev-%s/slot", entry->d_name);
                json_array_append_new(member_states, json_pack("{s:s,s:o,s:o}",
                    "device", entry->d_name, "state", known ? json_string(state) : json_null(),
                    "slot", known_int(unsigned_attribute(path, attribute))));
            }
            bytes = snprintf(child, sizeof(child), "%s/%s", children, entry->d_name);
            if (bytes < 0 || bytes >= (int)sizeof(child))
                info->incomplete = true;
            else
                collect_block(info, child, depth + 1, samples, count);
        }
        closedir(slaves);
    }
    if (member_states) {
        info->incomplete |= !stacked;
        json_decref(member_states);
    }
    if (stacked || member_states)
        return;
    if (unsigned_attribute(path, "partition") >= 0) {
        *strrchr(path, '/') = '\0';
        collect_block(info, path, depth + 1, samples, count);
        return;
    }
    json_int_t rotational = unsigned_attribute(path, "queue/rotational");
    const char *power = rotational == 0 ? "not-applicable" : disk_power(path, name, samples, count);
    info->rotating |= rotational == 1;
    info->solid_state |= rotational == 0;
    info->standby |= !strcmp(power, "standby") || !strcmp(power, "host-suspended");
    info->power_unknown |= rotational != 0 && !strcmp(power, "unknown");
    json_array_append_new(info->disks, json_pack("{s:s,s:o,s:s,s:o}",
        "device", name, "rotational", rotational < 0 ? json_null() : json_boolean(rotational),
        "power", power, "io_pending", known_int(pending)));
}

static void emit(json_t *document)
{
    if (!document || json_dumpf(document, stdout, JSON_COMPACT) || putchar('\n') == EOF)
        exit(4);
    json_decref(document);
}

int main(int argc, char **argv)
{
    bool gate = argc >= 4 && !strcmp(argv[1], "gate");
    bool no_wake = gate && !strcmp(argv[2], "adaptive");
    bool adaptive = no_wake || (gate && !strcmp(argv[2], "adaptive-wake"));
    int first = gate ? 3 : 2;
    if (argc <= first || argc - first > MAX_VOLUMES ||
        (gate ? !adaptive && strcmp(argv[2], "manual") : strcmp(argv[1], "inspect"))) {
        fputs("Usage: media-storage {inspect|gate adaptive|gate adaptive-wake|gate manual} ABSOLUTE_DIR...\n",
              stderr);
        return 2;
    }
    struct volume *volumes = calloc((size_t)(argc - first), sizeof(*volumes));
    if (!volumes)
        return 4;
    for (int i = first; i < argc; ++i) {
        if (!safe_path(argv[i])) {
            emit(json_pack("{s:i,s:b,s:s}", "schema", 1, "allowed", false, "reason", "invalid-library"));
            free(volumes);
            return 4;
        }
        volumes[i - first].path = argv[i];
    }
    if (!resolve_volumes(volumes, (size_t)(argc - first))) {
        emit(json_pack("{s:i,s:b,s:s}", "schema", 1, "allowed", false, "reason", "mount-unavailable"));
        free(volumes);
        return 4;
    }
    struct power_sample samples[MAX_BLOCK_DEVICES];
    size_t stored = read_power_cache(samples, MAX_BLOCK_DEVICES);
    struct block_info info = { .disks = json_array(), .arrays = json_array() };
    json_t *mounts = json_array();
    for (int i = 0; i < argc - first; ++i) {
        const struct volume *volume = &volumes[i];
        char path[sizeof(MEDIA_SYS "/dev/block/") + sizeof(volume->device)];
        snprintf(path, sizeof(path), MEDIA_SYS "/dev/block/%s", volume->device);
        if (access(path, F_OK)) {
            json_decref(mounts);
            json_decref(info.disks);
            json_decref(info.arrays);
            emit(json_pack("{s:i,s:b,s:s}", "schema", 1, "allowed", false, "reason", "unsupported-mount"));
            free(volumes);
            return 4;
        }
        collect_block(&info, path, 0, samples, stored);
        json_array_append_new(mounts, json_pack("{s:s,s:s,s:I,s:s,s:s}", "path", volume->path,
            "mountpoint", volume->mountpoint, "mount_id", (json_int_t)volume->id,
            "device", volume->device, "filesystem", volume->filesystem));
    }
    free(volumes);
    bool maintenance = !access(STORAGE_MAINTENANCE "/active", F_OK) ||
                       !access(STORAGE_MAINTENANCE "/stopping", F_OK);
    json_int_t memory = memory_available();
    double load = load_average();
    const char *reason = NULL;
    if (maintenance)
        reason = "maintenance";
    else if (info.rebuilding)
        reason = "raid-busy";
    else if (info.degraded)
        reason = "raid-degraded";
    else if (memory < MIN_MEMORY_KIB)
        reason = "memory";
    else if (no_wake && info.standby)
        reason = "standby";
    else if (no_wake && info.power_unknown)
        reason = "power-unknown";
    else if (adaptive && (info.io_busy || info.incomplete || load < 0 || load >= 1.0))
        reason = "load";

    const char *type = info.rotating ? (info.solid_state ? "mixed" : "rotational") :
                       info.solid_state ? "solid-state" : "unknown";
    emit(json_pack("{s:i,s:b,s:o,s:o,s:o,s:o,s:s,s:b,s:b,s:o,s:o}",
        "schema", 1, "allowed", reason == NULL, "reason", reason ? json_string(reason) : json_null(),
        "volumes", mounts, "disks", info.disks, "arrays", info.arrays, "media", type,
        "maintenance", maintenance, "io_busy", info.io_busy, "memory_available_kib", known_int(memory),
        "load_average", load < 0 ? json_null() : json_real(load)));
    return gate && reason ? 3 : 0;
}
