// One observation per maintenance tick. No admission decisions or device opens.
// The scheduler owns the runtime directory and serializes sample publication.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef ROOT
#define ROOT ""
#endif
#define STATE ROOT "/run/revival-storage-maintenance"
#define PROC ROOT "/proc/"
#define SYS ROOT "/sys/block/"
#define DIGITS "0123456789"
#define NA ULLONG_MAX
typedef unsigned long long counter;

enum { UNKNOWN, IDLE, FROZEN, CHECK, REPAIR, RECOVER, RESYNC, RESHAPE };
static const char *const actions[] = {NULL, "idle", "frozen", "check", "repair", "recover", "resync", "reshape"};
enum { CPU, IO, MEMORY, RESOURCES };
static const char *const pressure[] = {PROC "pressure/cpu", PROC "pressure/io", PROC "pressure/memory"};

struct disk {
    counter generation, inflight, busy_ms, weighted_ms;
};

struct sample {
    char boot[37];
    counter uptime, cpu[8], psi[RESOURCES], array;
    unsigned action;
    struct disk members[2];
};

static bool line(const char *path, char buf[512])
{
    FILE *f = fopen(path, "r");
    if (!f)
        return false;
    char *end = fgets(buf, 512, f) ? strchr(buf, '\n') : NULL;
    fclose(f);
    if (!end)
        return false;
    *end = 0;
    return true;
}

static counter number(const char *word)
{
    if (!word || !*word || word[strspn(word, DIGITS)])
        return NA;
    errno = 0;
    counter value = strtoull(word, NULL, 10);
    return errno ? NA : value;
}

static int fields(char *line, counter *values, int capacity)
{
    int n = 0;
    for (char *s = strtok(line, " \t"); s; s = strtok(NULL, " \t")) {
        if (n == capacity || (values[n++] = number(s)) == NA)
            return -1;
    }
    return n;
}

static counter available_memory(counter *total)
{
    FILE *f = fopen(PROC "meminfo", "r");
    if (!f)
        return NA;
    counter available = NA;
    char buf[256];
    for (int n = 0; n < 64 && fgets(buf, sizeof(buf), f); ++n) {
        char *key = strtok(buf, " \t");
        counter value = number(strtok(NULL, " \t"));
        char *unit = strtok(NULL, " \t");
        if (!key || !unit || strcmp(unit, "kB\n") || value > UINT_MAX)
            continue;
        if (!strcmp(key, "MemTotal:"))
            *total = value;
        if (!strcmp(key, "MemAvailable:")) {
            available = value;
            break;
        }
    }
    fclose(f);
    return *total && available <= *total ? available : NA;
}

static bool attr(const char *dev, const char *name, char buf[512])
{
    char path[128];
    int n = snprintf(path, sizeof(path), SYS "%s/%s", dev, name);
    return n > 0 && (size_t)n < sizeof(path) && line(path, buf);
}

static counter value(const char *dev, const char *name)
{
    char buf[512];
    return attr(dev, name, buf) ? number(buf) : NA;
}

static unsigned action(const char *array)
{
    char buf[512];
    if (attr(array, "md/sync_action", buf))
        for (unsigned i = IDLE; i <= RESHAPE; ++i)
            if (!strcmp(buf, actions[i]))
                return i;
    return UNKNOWN;
}

static bool member(const char *disk, counter seq, struct disk *out)
{
    char buf[512];
    counter stats[17];
    if (strncmp(disk, "sd", 2) || !disk[2] || strlen(disk) > 5 ||
        disk[2 + strspn(disk + 2, "abcdefghijklmnopqrstuvwxyz")])
        return false;
    if (!seq || seq == NA || value(disk, "diskseq") != seq || !attr(disk, "stat", buf))
        return false;
    int count = fields(buf, stats, 17);
    if ((count != 11 && count != 15 && count != 17) || stats[8] > UINT_MAX ||
        stats[9] > UINT_MAX || stats[10] > UINT_MAX || value(disk, "diskseq") != seq)
        return false;
    *out = (struct disk){seq, stats[8], stats[9], stats[10]};
    return true;
}

// The startup lock is released before sampling. Check the generation the
// scheduler validated for every device, both before and after the read.
static counter storage(int argc, char **argv, struct sample *s)
{
    const char *array = argv[1];
    counter seq = number(argv[argc == 7 ? 4 : 2]);
    if (strncmp(array, "md", 2) || number(array + 2) > UINT_MAX || strlen(array) > 12 ||
        !seq || seq == NA || value(array, "diskseq") != seq)
        return NA;
    unsigned before = action(array);
    counter speed = before >= CHECK ? value(array, "md/sync_speed") : NA;
    bool members = argc == 7 && member(argv[2], number(argv[5]), &s->members[0]) &&
        member(argv[3], number(argv[6]), &s->members[1]) &&
        s->members[0].generation != s->members[1].generation;
    if (value(array, "diskseq") == seq && action(array) == before) {
        if (members)
            s->array = seq;
        s->action = before;
        return speed <= 1048576 ? speed : NA;
    }
    return NA;
}

// The only private state is one fixed-size previous sample in tmpfs. A partial
// or stale record cannot supply a valid observation after restart.
static counter previous(const struct sample *now, struct sample *old)
{
    int dir = open(STATE, O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC | O_RDONLY);
    struct stat st;
    if (dir < 0 || fstat(dir, &st) || st.st_uid != geteuid() || (st.st_mode & 0022)) {
        if (dir >= 0)
            close(dir);
        return NA;
    }
    int fd = openat(dir, "workload.previous", O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
    bool valid = fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_uid == geteuid() &&
        (st.st_mode & 0777) == 0600 && st.st_nlink == 1 && st.st_size == sizeof(*old) &&
        read(fd, old, sizeof(*old)) == sizeof(*old) && !memcmp(now->boot, old->boot, sizeof(old->boot));
    if (fd >= 0)
        close(fd);
    unlinkat(dir, ".workload.next", 0);
    fd = openat(dir, ".workload.next", O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (fd >= 0) {
        bool written = write(fd, now, sizeof(*now)) == sizeof(*now);
        if (close(fd) || !written || renameat(dir, ".workload.next", dir, "workload.previous"))
            unlinkat(dir, ".workload.next", 0);
    }
    close(dir);
    counter elapsed = now->uptime - old->uptime;
    return valid && now->uptime > old->uptime && elapsed >= 2 && elapsed <= 600 ? elapsed : NA;
}

static counter percent(counter delta, counter total)
{
    return total && delta <= total ? (100 * delta + total / 2) / total : NA;
}

static void emit(const char *key, counter x)
{
    printf(",\"%s\":", key);
    if (x == NA)
        fputs("null", stdout);
    else
        printf("%llu", x);
}

static void render(const struct sample *s, const struct sample *old, counter seconds,
                   counter available, counter total, counter speed)
{
    counter cpu = NA, wait = NA, psi[RESOURCES] = {NA, NA, NA};
    if (seconds != NA) {
        counter ticks = 0;
        for (int i = 0; i < 8; ++i) {
            counter delta = s->cpu[i] - old->cpu[i];
            if (s->cpu[i] == NA || s->cpu[i] < old->cpu[i] || delta > UINT_MAX) {
                ticks = 0;
                break;
            }
            ticks += delta;
        }
        // Exclude idle, iowait and steal. Guest time is included in user/nice.
        if (ticks) {
            cpu = percent(ticks - (s->cpu[3] - old->cpu[3]) - (s->cpu[4] - old->cpu[4])
                          - (s->cpu[7] - old->cpu[7]), ticks);
            wait = percent(s->cpu[4] - old->cpu[4], ticks);
        }
        for (int i = 0; i < RESOURCES; ++i)
            if (s->psi[i] != NA && s->psi[i] >= old->psi[i])
                psi[i] = percent(s->psi[i] - old->psi[i], seconds * 1000000);
    }

    printf("{\"schema\":1,\"uptime_s\":%llu", s->uptime);
    emit("window_s", seconds);
    emit("cpu_pct", cpu);
    emit("iowait_pct", wait);
    emit("available_kib", available);
    emit("psi_cpu_pct", psi[CPU]);
    emit("psi_io_pct", psi[IO]);
    emit("psi_memory_pct", psi[MEMORY]);
    fputs(",\"md_action\":", stdout);
    if (s->action)
        printf("\"%s\"", actions[s->action]);
    else
        fputs("null", stdout);
    emit("md_speed_kib_s", speed);
    fputs(",\"members\":[", stdout);
    bool stable = seconds != NA && s->array && s->array == old->array;
    for (int i = 0; i < 2; ++i)
        stable &= s->members[i].generation == old->members[i].generation;
    bool low_io = stable, loaded = false;
    for (int i = 0; s->array && i < 2; ++i) {
        const struct disk *d = &s->members[i], *p = &old->members[i];
        counter busy = NA, queue = NA;
        if (stable && d->busy_ms >= p->busy_ms && d->weighted_ms >= p->weighted_ms) {
            busy = percent(d->busy_ms - p->busy_ms, seconds * 1000);
            queue = (d->weighted_ms - p->weighted_ms) / seconds;
        }
        if (busy >= 50 || queue >= 500 || d->inflight || p->inflight)
            low_io = false;
        if (busy != NA && queue != NA && busy >= 50 && queue >= 1000)
            loaded = true;
        printf("%s{\"in_flight\":%llu", i ? "," : "", d->inflight);
        emit("busy_pct", busy);
        emit("queue_milli", queue);
        putchar('}');
    }

    // These are load indicators, never evidence of a particular client.
    // MD sync traffic itself raises both utilization and weighted queue time.
    bool cpu_high = (cpu != NA && cpu >= 90) || (psi[CPU] != NA && psi[CPU] >= 10);
    bool memory_low = (available != NA && available * 10 < total) ||
        (psi[MEMORY] != NA && psi[MEMORY] >= 10);
    bool io_high = (psi[IO] != NA && psi[IO] >= 10) ||
        (loaded && s->action == IDLE && old->action == IDLE);
    const char *signal = "unknown";
    if (s->action >= CHECK)
        signal = "maintenance";
    else if (cpu_high + io_high + memory_low > 1)
        signal = "mixed";
    else if (cpu_high)
        signal = "cpu";
    else if (memory_low)
        signal = "memory";
    else if (io_high)
        signal = "io";
    else if (low_io && s->action == IDLE && old->action == IDLE && cpu < 60 && wait < 10 && available != NA)
        signal = "quiet";
    printf("],\"signal\":\"%s\",\"attribution\":\"unknown\"}\n", signal);
}

int main(int argc, char **argv)
{
    struct sample now = {0}, old = {0};
    char buf[512];
    if ((argc != 1 && argc != 3 && argc != 7) ||
        !line(PROC "sys/kernel/random/boot_id", buf) || strlen(buf) != 36)
        return 1;
    memcpy(now.boot, buf, 36);
    if (!line(PROC "uptime", buf) || !(now.uptime = number(strtok(buf, "."))) || now.uptime > UINT_MAX)
        return 1;
    counter cpu[10];
    if (line(PROC "stat", buf) && !strncmp(buf, "cpu ", 4) && fields(buf + 4, cpu, 10) >= 8)
        memcpy(now.cpu, cpu, sizeof(now.cpu));
    else
        now.cpu[0] = NA;
    counter total = 0;
    counter available = available_memory(&total);
    for (int i = 0; i < RESOURCES; ++i) {
        char *p;
        now.psi[i] = line(pressure[i], buf) && !strncmp(buf, "some ", 5) && (p = strstr(buf, " total="))
            ? number(p + 7) : NA;
    }
    counter speed = argc == 1 ? NA : storage(argc, argv, &now);
    counter seconds = previous(&now, &old);
    render(&now, &old, seconds, available, total, speed);
    return fflush(stdout) || ferror(stdout);
}
