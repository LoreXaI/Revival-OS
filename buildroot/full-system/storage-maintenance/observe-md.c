#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <poll.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>

#define VALUE_LENGTH 64

enum attribute { ACTION, COMPLETED, MINIMUM, MAXIMUM, MISMATCH, LAST, DEGRADED, ATTRIBUTES };

static const char *const names[ATTRIBUTES] = {
    "sync_action", "sync_completed", "sync_min", "sync_max", "mismatch_cnt", "last_sync_action", "degraded"
};

static bool read_value(int fd, char value[VALUE_LENGTH])
{
    if (lseek(fd, 0, SEEK_SET) < 0)
        return false;
    ssize_t size = read(fd, value, VALUE_LENGTH - 1);
    if (size < 2 || size == VALUE_LENGTH - 1 || value[size - 1] != '\n')
        return false;
    value[size - 1] = '\0';
    return true;
}

static bool equals(int fd, const char *expected)
{
    char value[VALUE_LENGTH];
    return read_value(fd, value) && strcmp(value, expected) == 0;
}

static bool full_range(const int attrs[ATTRIBUTES])
{
    return equals(attrs[MINIMUM], "0") && equals(attrs[MAXIMUM], "max") && equals(attrs[DEGRADED], "0");
}

static bool decimal(const char *text, unsigned long long *number)
{
    char extra;
    size_t digits = strspn(text, "0123456789");
    return digits > 0 && digits <= 18 && text[digits] == '\0' &&
           (digits == 1 || text[0] != '0') && sscanf(text, "%llu%c", number, &extra) == 1;
}

static bool position(char *value, unsigned long long *current, unsigned long long *total)
{
    char *separator = strstr(value, " / ");
    if (!separator)
        return false;
    *separator = '\0';
    return decimal(value, current) && decimal(separator + 3, total) && *total > 0 && *current <= *total;
}

static bool record_result(int output, const char *result, unsigned long long mismatches)
{
    char row[VALUE_LENGTH];
    int size = snprintf(row, sizeof(row), "%s %llu\n", result, mismatches);
    return size > 0 && (size_t)size < sizeof(row) && pwrite(output, row, (size_t)size, 0) == size;
}

static int pending_action(int fd)
{
    struct pollfd immediate = {.fd = fd, .events = POLLPRI};
    return poll(&immediate, 1, 0);
}

// Keep only read descriptors during the check. A live writable descriptor
// would prevent restoring the sysfs superblock to read-only after the ACK.
// The directory remains pinned to the original MD object, including on cancel.
static bool request_action(int md, int action, const char *request)
{
    int fd = openat(md, names[ACTION], O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    size_t size = strlen(request);
    bool sent = pending_action(action) == 0 && write(fd, request, size) == (ssize_t)size;
    return close(fd) == 0 && sent;
}

static void observe(int md, const int attrs[ATTRIBUTES], int output, int control)
{
    struct pollfd notify[] = {{.fd = attrs[ACTION], .events = POLLPRI},
                              {.fd = attrs[COMPLETED], .events = POLLPRI},
                              {.fd = control, .events = POLLIN}};
    unsigned long long previous = 0, expected_total = 0, mismatches = 0;

    for (;;) {
        char action[VALUE_LENGTH], value[VALUE_LENGTH];
        unsigned long long current, total, sectors;
        bool cancel = (notify[2].revents & POLLIN) != 0;
        // Check before reading sync_action, which consumes its notification.
        if (cancel && pending_action(attrs[ACTION]) != 0)
            notify[0].revents |= POLLPRI;
        if (!read_value(attrs[ACTION], action) || !full_range(attrs))
            return;
        if (strcmp(action, "idle") == 0) {
            if (previous != 0 && equals(attrs[LAST], "check") &&
                read_value(attrs[MISMATCH], value) && decimal(value, &sectors) &&
                sectors == mismatches && equals(attrs[ACTION], "idle")) {
                if (sectors > 0)
                    record_result(output, "mismatch", sectors);
                else if (previous == expected_total)
                    record_result(output, "passed", 0);
            }
            return;
        }
        if (strcmp(action, "check") != 0 || !read_value(attrs[COMPLETED], value))
            return;

        // A new action notification while observing a check can also mean
        // that it stopped and another check took its place before we saw it.
        if (notify[0].revents & POLLPRI)
            return;
        if (position(value, &current, &total)) {
            if (current < previous || (expected_total && total != expected_total))
                return;
            if (current > 0 && (!read_value(attrs[MISMATCH], value) ||
                                !decimal(value, &sectors) || sectors < mismatches))
                return;
            previous = current;
            expected_total = total;
            if (current > 0)
                mismatches = sectors;
        } else if (strcmp(value, "none") == 0 && previous > 0) {
            // Retirement can race this sample. The next pass still has to see
            // idle and confirm the last in-flight observation.
            if (!equals(attrs[ACTION], "idle"))
                return;
            continue;
        } else if (previous > 0 || (strcmp(value, "none") != 0 && strcmp(value, "delayed") != 0)) {
            return;
        }

        if (cancel) {
            if (request_action(md, attrs[ACTION], "idle\n") && mismatches > 0)
                record_result(output, "mismatch", mismatches);
            return;
        }

        // Linux MD 6.12 reports the fully drained range on sync_completed and
        // notifies pollers before clearing RUNNING. A notification alone cannot
        // prove completion, and the final text value can already be gone.
        int ready;
        do {
            ready = poll(notify, sizeof(notify) / sizeof(*notify), 30000);
        } while (ready < 0 && errno == EINTR);
        if (ready < 0 || ((notify[0].revents | notify[1].revents) & (POLLHUP | POLLNVAL)))
            return;
    }
}

static int open_observation(const char *path)
{
    int fd = open(path, O_RDWR | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return -1;
    struct stat info;
    if (fstat(fd, &info) == 0 && S_ISREG(info.st_mode) && (info.st_mode & 07777) == 0600 &&
        info.st_uid == 0 && info.st_gid == 0 && info.st_nlink == 1 && info.st_size == 0)
        return fd;
    close(fd);
    return -1;
}

static int open_control(const char *path, int access)
{
    int fd = open(path, access | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return -1;
    struct stat info;
    if (fstat(fd, &info) == 0 && S_ISFIFO(info.st_mode) && (info.st_mode & 07777) == 0600 &&
        info.st_uid == 0 && info.st_gid == 0 && info.st_nlink == 1)
        return fd;
    close(fd);
    return -1;
}

static int cancel_check(const char *path)
{
    int fd = open_control(path, O_WRONLY);
    if (fd < 0 || write(fd, "1", 1) != 1)
        return 1;
    struct pollfd reader = {.fd = fd};
    // The writer sees POLLERR once the observer closes the last reader.
    return !(poll(&reader, 1, 2000) > 0 && (reader.revents & POLLERR));
}

static int start(const char *md_path, int output, const char *control_path)
{
    int md = open(md_path, O_DIRECTORY | O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    int control = open_control(control_path, O_RDWR);
    struct statfs fs;
    if (control < 0 || md < 0 || fstatfs(md, &fs) != 0 || (unsigned long)fs.f_type != SYSFS_MAGIC ||
        flock(output, LOCK_EX | LOCK_NB) != 0)
        return 1;

    int attrs[ATTRIBUTES];
    for (size_t i = 0; i < ATTRIBUTES; i++) {
        attrs[i] = openat(md, names[i], O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
        if (attrs[i] < 0)
            return 1;
    }
    int ack[2];
    if (pipe2(ack, O_CLOEXEC) != 0)
        return 1;
    pid_t watcher = fork();
    if (watcher < 0)
        return 1;
    if (watcher > 0) {
        char started;
        close(ack[1]);
        return !(read(ack[0], &started, 1) == 1 && started == '1');
    }

    close(ack[0]);
    if (setsid() < 0 || !full_range(attrs) || !equals(attrs[COMPLETED], "none") ||
        !equals(attrs[ACTION], "idle") || !request_action(md, attrs[ACTION], "check\n"))
        _exit(1);
    if (write(ack[1], "1", 1) != 1)
        _exit(1);
    close(ack[1]);
    observe(md, attrs, output, control);
    _exit(0);
}

int main(int argc, char **argv)
{
    if (geteuid() != 0 || (argc != 3 && argc != 5))
        return 1;
    if (argc == 3 && strcmp(argv[1], "cancel") == 0)
        return cancel_check(argv[2]);
    int output = open_observation(argv[argc == 5 ? 3 : 2]);
    if (output < 0)
        return 1;
    if (argc == 3 && strcmp(argv[1], "running") == 0)
        return !(flock(output, LOCK_EX | LOCK_NB) != 0 && errno == EWOULDBLOCK);
    if (argc == 5 && strcmp(argv[1], "start") == 0)
        return start(argv[2], output, argv[4]);
    return 1;
}
