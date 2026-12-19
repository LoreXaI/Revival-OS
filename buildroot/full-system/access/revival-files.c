#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "file-operations.h"
#include "media-move.h"
#include "../../package/revival-lan-observer/config-protocol.h"

#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <inttypes.h>
#include <pwd.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <unistd.h>

#define DATA "/srv/revival/data"
#define STATE "/var/lib/revival-state"
#define STATE_CHECK "/usr/sbin/revival-state"
#define ACCESS "/usr/sbin/revival-access"
#define RAID_CHECK "/usr/sbin/revival-raid-read-write"
#define RAID_LOCK "/run/revival-raid-startup.lock"
#define RO_OWNER "/run/revival-raid-startup.owner"
#define MD_SYS "/sys/class/block/md0"
#define AMULE_CONFIG "/usr/libexec/revival/config/adapters/amule"
#define DIRECTORY (O_PATH | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
#define REGULAR (O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)

enum { ROOTS_LIMIT = 16384, ROOTS_MAX = 32 };

struct file_request {
    const char *action;
    const char *share;
    const char *relative;
    const char *name;
    const char *destination;
    const char *new_name;
    size_t offset;
    bool list;
};

struct data_view {
    uint64_t mount_id;
    bool writable;
};

struct file_view {
    bool writable;
    bool volume;
    bool administrator;
    bool amule;
    bool amule_visible;
    json_t *media_destinations;
};

static int report(int status, const char *error)
{
    json_auto_t *body = json_pack("{s:s}", "error", error);
    if (body && json_dumpf(body, stdout, JSON_COMPACT) == 0)
        fputc('\n', stdout);
    return status;
}

static int file_error(int error)
{
    int status;
    switch (error) {
    case EINVAL:
    case ENAMETOOLONG:
    case EXDEV:
    case ENOTDIR:
    case ELOOP:
    case EOPNOTSUPP: status = CONFIG_INVALID; break;
    case EACCES:
    case EPERM:
    case EROFS: status = CONFIG_FORBIDDEN; break;
    case ENOENT: status = CONFIG_NOT_FOUND; break;
    case EEXIST:
    case ENOTEMPTY:
    case ESTALE:
    case EAGAIN:
    case EISDIR:
    case EBUSY: status = CONFIG_CONFLICT; break;
    default: status = CONFIG_UNAVAILABLE; break;
    }
    return report(status, revival_files_error(error));
}

static int output(const json_t *value)
{
    if (!value || json_dumpf(value, stdout, JSON_COMPACT) ||
        fputc('\n', stdout) == EOF || fflush(stdout))
        return CONFIG_UNAVAILABLE;
    return CONFIG_OK;
}

static const char *string(const json_t *body, const char *key, size_t limit)
{
    const json_t *value = json_object_get(body, key);
    const char *text = json_string_value(value);
    size_t length = json_string_length(value);
    return text && length <= limit && strlen(text) == length ? text : NULL;
}

static bool uid_argument(const char *text)
{
    if (!*text || strlen(text) > 10 || text[0] == '-' ||
        (*text == '0' && text[1]) || text[strspn(text, "0123456789")])
        return false;
    errno = 0;
    return strtoumax(text, NULL, 10) < UINT32_MAX && !errno;
}

static bool actor_name(const char *name)
{
    return name[0] >= 'a' && name[0] <= 'z' && strlen(name) <= 32 &&
        !name[strspn(name, "abcdefghijklmnopqrstuvwxyz0123456789_-")];
}

static json_t *request_body(void)
{
    char buffer[CONFIG_MAX_BODY + 1];
    size_t length = 0;
    while (length < sizeof(buffer)) {
        ssize_t got = read(STDIN_FILENO, buffer + length, sizeof(buffer) - length);
        if (got < 0 && errno == EINTR)
            continue;
        if (got <= 0)
            return got < 0 ? NULL : json_loadb(buffer, length, JSON_REJECT_DUPLICATES, NULL);
        length += (size_t)got;
    }
    return NULL;
}

static bool parse_request(const json_t *body, const char *action, struct file_request *request)
{
    if (!json_is_object(body))
        return false;
    size_t fields = json_object_size(body);
    request->action = action;
    request->list = !strcmp(action, "list");
    if (request->list && !fields)
        return true;
    request->share = string(body, "share", 32);
    if (!request->share || !*request->share)
        return false;
    request->relative = string(body, "path", REVIVAL_FILES_MAX_PATH);
    if (request->list) {
        const json_t *path = json_object_get(body, "path");
        const json_t *offset = json_object_get(body, "offset");
        json_int_t position = json_integer_value(offset);
        if (fields != 1u + (path != NULL) + (offset != NULL) ||
            (path && !request->relative) ||
            (offset && (!json_is_integer(offset) || position < 0 || position >= REVIVAL_FILES_MAX_OFFSET)))
            return false;
        if (!request->relative)
            request->relative = "";
        request->offset = (size_t)position;
        return true;
    }

    request->name = string(body, "name", 255);
    if (!request->relative || !request->name || !*request->name)
        return false;
    if (!strcmp(action, "rename")) {
        request->new_name = string(body, "new_name", 255);
        return fields == 4 && request->new_name && *request->new_name;
    }
    if (!strcmp(action, "move")) {
        request->destination = string(body, "destination", REVIVAL_FILES_MAX_PATH);
        return fields == 4 && request->destination;
    }
    return (!strcmp(action, "delete") || !strcmp(action, "mkdir")) && fields == 3;
}

static int child_status(pid_t child)
{
    int status;
    pid_t observed;
    do {
        observed = waitpid(child, &status, 0);
    } while (observed < 0 && errno == EINTR);
    return observed == child && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static int command(char *const argv[], int lock, int output_fd)
{
    pid_t child = fork();
    if (child < 0)
        return -1;
    if (!child) {
        int null = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (null < 0 || dup2(null, STDIN_FILENO) < 0 ||
            dup2(output_fd < 0 ? null : output_fd, STDOUT_FILENO) < 0 ||
            dup2(null, STDERR_FILENO) < 0 ||
            (lock >= 0 && fcntl(lock, F_SETFD, 0) < 0))
            _exit(126);
        char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL};
        execve(argv[0], argv, env);
        _exit(127);
    }
    return child_status(child);
}

static bool root_file(int fd, mode_t mode, size_t limit)
{
    struct stat status;
    return fd >= 0 && !fstat(fd, &status) && status.st_mode == mode &&
        status.st_uid == 0 && status.st_gid == 0 &&
        (S_ISDIR(mode) || (status.st_nlink == 1 && status.st_size >= 0 &&
            (uintmax_t)status.st_size <= limit));
}

static int shared_lock(const char *path, bool directory)
{
    int flags = O_RDONLY | REGULAR | (directory ? O_DIRECTORY : 0);
    int fd = open(path, flags);
    mode_t mode = directory ? S_IFDIR | 0700 : S_IFREG | 0600;
    if (fd < 0)
        return -1;
    if (!root_file(fd, mode, 32)) {
        close(fd);
        errno = EPERM;
        return -1;
    }
    if (flock(fd, LOCK_SH | LOCK_NB)) {
        int error = errno;
        close(fd);
        errno = error;
        return -1;
    }
    return fd;
}

static json_t *approved_roots(int state, char *actor, char *uid, char *admin)
{
    int reply = memfd_create("revival-files-roots", MFD_CLOEXEC);
    if (reply < 0)
        return NULL;
    char descriptor[16];
    snprintf(descriptor, sizeof(descriptor), "%d", state);
    char *const argv[] = {ACCESS, "--file-roots-locked", descriptor, actor, uid, admin, NULL};
    struct stat metadata;
    json_auto_t *record = NULL;
    if (command(argv, state, reply) == 0 && !fstat(reply, &metadata) &&
        metadata.st_size > 0 && metadata.st_size <= ROOTS_LIMIT && lseek(reply, 0, SEEK_SET) == 0)
        record = json_loadfd(reply, JSON_REJECT_DUPLICATES, NULL);
    close(reply);
    json_t *roots = json_object_get(record, "roots");
    if (!json_is_object(record) || json_object_size(record) != 1 ||
        !json_is_array(roots) || json_array_size(roots) > ROOTS_MAX)
        return NULL;
    size_t index;
    json_t *root;
    json_array_foreach(roots, index, root) {
        const char *name = string(root, "name", 32);
        const char *directory = string(root, "directory", REVIVAL_FILES_MAX_PATH);
        const char *permission = string(root, "permission", 5);
        if (json_object_size(root) != 3 || !name || !*name || !directory || !*directory ||
            *directory == '/' || !permission ||
            (strcmp(permission, "read") && strcmp(permission, "write")))
            return NULL;
    }
    return json_incref(roots);
}

static json_t *visible_roots(const json_t *roots)
{
    json_t *visible = json_array();
    if (!visible)
        return NULL;
    size_t index;
    json_t *row;
    json_array_foreach(roots, index, row) {
        const char *permission = string(row, "permission", 5);
        json_t *item = json_pack("{s:s,s:s}", "name", string(row, "name", 32),
                                 "permission", permission);
        if (!item || json_array_append_new(visible, item)) {
            json_decref(visible);
            return NULL;
        }
    }
    return visible;
}

static uint64_t mount_id(int fd)
{
    char path[64], line[96];
    snprintf(path, sizeof(path), "/proc/self/fdinfo/%d", fd);
    FILE *info = fopen(path, "re");
    if (!info)
        return 0;
    uint64_t id = 0;
    while (fgets(line, sizeof(line), info)) {
        if (sscanf(line, "mnt_id: %" SCNu64, &id) == 1)
            break;
    }
    fclose(info);
    return id;
}

static bool option(const char *list, const char *wanted)
{
    size_t length = strlen(wanted);
    const char *match = list;
    while ((match = strstr(match, wanted))) {
        if ((match == list || match[-1] == ',') &&
            (!match[length] || match[length] == ',' || match[length] == '\n'))
            return true;
        match += length;
    }
    return false;
}

static bool data_mount(int fd, struct data_view *view, char device[32])
{
    struct stat volume, block;
    if (fstat(fd, &volume) || lstat("/dev/md0", &block) ||
        !S_ISDIR(volume.st_mode) || !S_ISBLK(block.st_mode) || volume.st_dev != block.st_rdev)
        return false;
    snprintf(device, 32, "%u:%u", major(volume.st_dev), minor(volume.st_dev));
    view->mount_id = mount_id(fd);
    if (!view->mount_id)
        return false;

    FILE *info = fopen("/proc/self/mountinfo", "re");
    if (!info)
        return false;
    char *line = NULL;
    size_t capacity = 0;
    unsigned seen = 0;
    bool valid = false;
    while (getline(&line, &capacity, info) >= 0) {
        char *rest;
        char *id = strtok_r(line, " ", &rest);
        (void)strtok_r(NULL, " ", &rest);
        char *number = strtok_r(NULL, " ", &rest);
        char *root = strtok_r(NULL, " ", &rest);
        char *mountpoint = strtok_r(NULL, " ", &rest);
        char *flags = strtok_r(NULL, " ", &rest);
        if (!mountpoint || strcmp(mountpoint, DATA))
            continue;
        seen++;
        if (!id || !number || !root || !flags || strcmp(number, device) || strcmp(root, "/") ||
            strtoumax(id, NULL, 10) != view->mount_id)
            continue;
        char *token;
        do {
            token = strtok_r(NULL, " ", &rest);
        } while (token && strcmp(token, "-"));
        char *type = strtok_r(NULL, " ", &rest);
        (void)strtok_r(NULL, " ", &rest);
        char *super = strtok_r(NULL, " ", &rest);
        if (!type || strcmp(type, "ext4") || !super)
            continue;
        bool noreplay = option(super, "norecovery") || option(super, "noload");
        view->writable = option(flags, "rw") && option(super, "rw") && !noreplay;
        valid = view->writable || (option(flags, "ro") && option(super, "ro") && noreplay);
    }
    free(line);
    valid = valid && seen == 1 && !ferror(info);
    fclose(info);
    return valid;
}

static bool text_equals(const char *path, const char *wanted)
{
    FILE *file = fopen(path, "re");
    if (!file)
        return false;
    char text[64];
    bool matches = fgets(text, sizeof(text), file) &&
        strlen(text) == strlen(wanted) + 1 && text[strlen(wanted)] == '\n' &&
        !memcmp(text, wanted, strlen(wanted)) && fgetc(file) == EOF && !ferror(file);
    fclose(file);
    return matches;
}

static bool verified_read_only(const struct data_view *view, const char *device)
{
    int fd = open(RO_OWNER, O_RDONLY | REGULAR);
    if (!root_file(fd, S_IFREG | 0600, 256)) {
        if (fd >= 0)
            close(fd);
        return false;
    }
    FILE *record = fdopen(fd, "r");
    if (!record) {
        close(fd);
        return false;
    }
    char diskseq[32], actual[32], uuid[36], extra;
    uint64_t expected;
    bool same = fscanf(record, "%31s %31s %35s %" SCNu64 " %c",
                       diskseq, actual, uuid, &expected, &extra) == 4 &&
        !ferror(record) && expected == view->mount_id && !strcmp(actual, device);
    fclose(record);
    return same && strlen(uuid) == 35 && strspn(uuid, "0123456789abcdef:") == 35 &&
        text_equals(MD_SYS "/diskseq", diskseq) && text_equals(MD_SYS "/dev", device) &&
        text_equals(MD_SYS "/md/array_state", "readonly") &&
        text_equals(MD_SYS "/md/sync_action", "idle") &&
        text_equals(MD_SYS "/md/degraded", "0");
}

static bool under(const char *path, const char *directory)
{
    size_t length = strlen(directory);
    return path && !strncmp(path, directory, length) && (!path[length] || path[length] == '/');
}

static bool uses_amule_entry(const char *path, const char *name)
{
    return path && (under(path, "amule") || (!*path && name && !strcmp(name, "amule")));
}

static int amule_completed(int base, int *verified_branch, char actual[49])
{
    int reply = memfd_create("revival-files-amule", MFD_CLOEXEC);
    if (reply < 0)
        return -1;
    char *const argv[] = {AMULE_CONFIG, "read", NULL};
    char name[49] = {0};
    FILE *stream = fdopen(reply, "r");
    if (!stream) {
        close(reply);
        return -1;
    }
    if (!command(argv, -1, reply) && !fseek(stream, 0, SEEK_SET)) {
        static const char prefix[] = "incoming_dir\t";
        char line[256];
        while (fgets(line, sizeof(line), stream)) {
            if (strncmp(line, prefix, sizeof(prefix) - 1))
                continue;
            const char *value = line + sizeof(prefix) - 1;
            size_t length = strcspn(value, "\n");
            const char *letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
            if (length && length < sizeof(name) && value[length] == '\n' && strchr(letters, value[0]) &&
                strspn(value, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-") == length)
                memcpy(name, value, length);
            break;
        }
    }
    fclose(stream);
    if (!*name) {
        errno = ENOENT;
        return -1;
    }
    int branch = revival_files_open_directory(base, "amule");
    struct stat status;
    if (branch < 0)
        return -1;
    int directory = -1;
    if (!fstat(branch, &status) && status.st_uid == 0 && status.st_gid == 0 &&
        status.st_mode == (S_IFDIR | 0711))
        directory = revival_files_open_directory(branch, name);
    if (directory < 0 || fstat(directory, &status) || (status.st_mode & ~S_IRWXG) != (S_IFDIR | 0700) ||
        status.st_uid != 454 || status.st_gid != 454) {
        if (directory >= 0)
            close(directory);
        close(branch);
        errno = ENOENT;
        return -1;
    }
    *verified_branch = branch;
    strcpy(actual, name);
    return directory;
}

/* Resolve the same native publication policy as the Media launcher. Work only
 * within the selected RW volume, using each service's real effective UID/GID
 * to check the destination. Media sees this directory as its own RO bind root.
 */
static bool destination_access(int volume, int folder, const char *path, bool media)
{
    pid_t pid = fork();
    if (pid < 0)
        return false;
    if (pid == 0) {
        struct passwd *pw = getpwnam(media ? "revival-media" : "revival");
        if (!pw || !pw->pw_uid || !pw->pw_gid ||
            (media && (pw->pw_uid != 455 || pw->pw_gid != 455)) ||
            setgroups(0, NULL) || setgid(pw->pw_gid) || setuid(pw->pw_uid))
            _exit(1);
        int target = media ? folder : revival_files_open_directory(volume, path);
        struct stat expected, actual;
        if (target < 0 || fstat(folder, &expected) || fstat(target, &actual) ||
            actual.st_dev != expected.st_dev || actual.st_ino != expected.st_ino)
            _exit(1);
        _exit(faccessat(target, ".", (media ? R_OK : W_OK) | X_OK, 0) != 0);
    }
    return child_status(pid) == 0;
}

static json_t *media_directories(int volume, const char *selected, int *destination)
{
    json_t *list = json_array();
    if (!list)
        return NULL;
    int fd = memfd_create("revival-media-directories", MFD_CLOEXEC);
    if (fd < 0)
        return list;
    FILE *stream = fdopen(fd, "r");
    if (!stream) {
        close(fd);
        return list;
    }
    char *const argv[] = {"/usr/sbin/revival-media", "file-directories", NULL};
    if (command(argv, -1, fd) == 0 && !fseek(stream, 0, SEEK_SET)) {
        char line[194];
        while (json_array_size(list) < 8 && fgets(line, sizeof(line), stream)) {
            size_t length = strcspn(line, "\n");
            if (!length || line[length] != '\n')
                break;
            line[length] = 0;
            if (under(line, "amule") || (selected && strcmp(selected, line)))
                continue;
            int path = revival_files_open_directory(volume, line);
            if (path < 0)
                continue;
            if (destination_access(volume, path, line, false) && destination_access(volume, path, line, true)) {
                if (selected)
                    *destination = openat(path, ".", O_DIRECTORY | O_RDONLY | O_CLOEXEC);
                if (json_array_append_new(list, json_string(line))) {
                    close(path);
                    json_decref(list);
                    list = NULL;
                    break;
                }
            }
            close(path);
        }
    }
    fclose(stream);
    return list;
}

static bool enter_share(int share, bool amule, pid_t supervisor)
{
    struct passwd entry, *account;
    char buffer[2048];
    if (getpwnam_r(amule ? "revival-amule" : "revival", &entry, buffer, sizeof(buffer), &account) ||
        !account || !entry.pw_uid || !entry.pw_gid ||
        (amule && (entry.pw_uid != 454 || entry.pw_gid != 454)))
        return false;
    return !prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) &&
        !fchdir(share) && !chroot(".") && !chdir("/") &&
        !setgroups(0, NULL) && !setresgid(entry.pw_gid, entry.pw_gid, entry.pw_gid) &&
        !setresuid(entry.pw_uid, entry.pw_uid, entry.pw_uid) &&
        !prctl(PR_SET_PDEATHSIG, SIGKILL, 0, 0, 0) && getppid() == supervisor;
}

static int protect_amule_entry(json_t *page, bool visible)
{
    json_t *entries = json_object_get(page, "entries");
    size_t index;
    json_t *entry;
    json_array_foreach(entries, index, entry) {
        if (strcmp(json_string_value(json_object_get(entry, "name")), "amule"))
            continue;
        if (!visible)
            return json_array_remove(entries, index);
        if (json_object_set_new(entry, "can_rename", json_false()) ||
            json_object_set_new(entry, "can_move", json_false()) ||
            json_object_set_new(entry, "can_delete", json_false()) ||
            json_object_set_new(entry, "can_receive", json_false()))
            return -1;
        break;
    }
    return 0;
}

static int serve_files(int share, const struct file_request *request, const struct file_view *view, pid_t supervisor)
{
    if (!enter_share(share, view->amule, supervisor))
        return report(CONFIG_UNAVAILABLE, "unavailable");
    if (request->list) {
        const char *relative = request->relative;
        if (view->amule)
            relative += strlen("amule") + (relative[strlen("amule")] == '/');
        json_auto_t *result = revival_files_list(share, request->share, relative,
                                               request->offset, view->writable);
        if (!result)
            return file_error(errno);
        if (view->media_destinations) {
            if (json_object_set(result, "media_destinations", view->media_destinations))
                return report(CONFIG_UNAVAILABLE, "unavailable");
            size_t index;
            json_t *item;
            json_array_foreach(json_object_get(result, "entries"), index, item) {
                const char *name = string(item, "name", 255);
                bool allowed = name && json_array_size(view->media_destinations) &&
                    media_file_ready(share, name);
                if (json_object_set_new(item, "can_move_to_media", json_boolean(allowed)))
                    return report(CONFIG_UNAVAILABLE, "unavailable");
            }
        }
        if ((view->volume && !*request->relative && protect_amule_entry(result, view->amule_visible)) ||
            (view->amule && json_object_set_new(result, "path", json_string(request->relative))) ||
            json_object_set_new(result, "volume", json_boolean(view->volume)) ||
            json_object_set_new(result, "amule_visible", json_boolean(view->amule_visible)) ||
            json_object_set_new(result, "amule_completed", json_boolean(view->amule)))
            return report(CONFIG_UNAVAILABLE, "unavailable");
        return output(result);
    }
    if (revival_files_mutate(share, request->action, request->relative, request->name,
                            request->destination, request->new_name, view->writable))
        return file_error(errno);
    json_auto_t *result = json_pack("{s:b}", "ok", true);
    return output(result);
}

int main(int argc, char **argv)
{
    if (getuid() || geteuid())
        return report(CONFIG_FORBIDDEN, "forbidden");
    if (argc != 5 || !actor_name(argv[2]) || !uid_argument(argv[3]) ||
        (strcmp(argv[4], "0") && strcmp(argv[4], "1")))
        return report(CONFIG_INVALID, "invalid");
    json_auto_t *body = request_body();
    struct file_request request = {0};
    if (!parse_request(body, argv[1], &request))
        return report(CONFIG_INVALID, "invalid");

    /* Hold these locks to process exit so a policy change or a RAID mode
     * transition cannot occur between authorization and a filesystem call.
     */
    int raid_lock = request.share ? shared_lock(RAID_LOCK, false) : -1;
    if (request.share && raid_lock < 0)
        return report(CONFIG_UNAVAILABLE, errno == EAGAIN ? "storage_busy" : "volume_unavailable");
    char *const verify_state[] = {STATE_CHECK, "require", NULL};
    if (command(verify_state, -1, -1))
        return report(CONFIG_UNAVAILABLE, "unavailable");
    int state = shared_lock(STATE, true);
    if (state < 0)
        return report(CONFIG_UNAVAILABLE, "unavailable");
    json_auto_t *roots = approved_roots(state, argv[2], argv[3], argv[4]);
    if (!roots)
        return report(CONFIG_UNAVAILABLE, "unavailable");
    if (!request.share) {
        json_auto_t *visible = visible_roots(roots);
        return output(visible);
    }

    size_t index;
    json_t *root;
    const char *directory = NULL;
    bool writable = false;
    json_array_foreach(roots, index, root) {
        if (!strcmp(string(root, "name", 32), request.share)) {
            directory = string(root, "directory", REVIVAL_FILES_MAX_PATH);
            writable = !strcmp(string(root, "permission", 5), "write");
            break;
        }
    }
    if (!directory)
        return report(CONFIG_FORBIDDEN, "forbidden");
    struct file_view files = {
        .volume = !strcmp(directory, "."),
        .administrator = !strcmp(argv[4], "1"),
    };
    files.amule = files.volume && under(request.relative, "amule");
    bool media_source = files.volume && files.administrator && writable && !strcmp(request.relative, "amule");
    bool media_move = media_source && !strcmp(request.action, "move");
    if (files.volume && !media_move) {
        if (files.amule && !files.administrator)
            return report(CONFIG_FORBIDDEN, "forbidden");
        writable = writable && !uses_amule_entry(request.relative, request.list ? NULL : request.name) &&
            !uses_amule_entry(request.relative, request.new_name) &&
            !uses_amule_entry(request.destination, request.name);
    }
    if (!request.list && !writable)
        return report(CONFIG_FORBIDDEN, "read_only");

    int base = open(DATA, DIRECTORY);
    struct data_view view = {0};
    char device[32];
    if (base < 0 || !data_mount(base, &view, device))
        return report(CONFIG_UNAVAILABLE, "volume_unavailable");
    /* These requests use the existing owned mount under the RAID lock.
     * A healthy consistency check does not require stopping file access. */
    char *const verify_raid[] = {RAID_CHECK, "live-status", NULL};
    if (view.writable ? command(verify_raid, -1, -1) != 0 : !verified_read_only(&view, device))
        return report(CONFIG_UNAVAILABLE, "volume_unavailable");
    writable = writable && view.writable;
    if (!request.list && !writable)
        return report(CONFIG_FORBIDDEN, "read_only");

    files.writable = writable;
    struct stat amule_status;
    files.amule_visible = files.volume && files.administrator &&
        !fstatat(base, "amule", &amule_status, AT_SYMLINK_NOFOLLOW) &&
        amule_status.st_mode == (S_IFDIR | 0711) && amule_status.st_uid == 0 && amule_status.st_gid == 0;
    int branch = -1;
    char incoming_name[49];
    int share = files.amule ? amule_completed(base, &branch, incoming_name) :
        revival_files_open_directory(base, strcmp(directory, ".") ? directory : "");
    if (share < 0)
        return files.amule ? report(CONFIG_NOT_FOUND, "amule_completed_unavailable") : file_error(errno);
    json_auto_t *destinations = NULL;
    if (media_source && view.writable && (request.list || media_move)) {
        struct passwd *owner = getpwnam("revival");
        if (!owner || !owner->pw_uid || owner->pw_uid == 454 || owner->pw_uid == 455)
            return report(CONFIG_UNAVAILABLE, "unavailable");
        uid_t owner_id = owner->pw_uid;
        int destination = -1;
        destinations = media_directories(base, media_move ? request.destination : NULL, &destination);
        if (!destinations)
            return report(CONFIG_UNAVAILABLE, "unavailable");
        if (media_move && destination < 0)
            return report(CONFIG_FORBIDDEN, "media_destination_unavailable");
        if (request.list) {
            files.writable = false;
            files.media_destinations = destinations;
        }
        int source = openat(share, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        if (branch < 0 || source < 0)
            return report(CONFIG_UNAVAILABLE, "amule_completed_unavailable");
        int stage = media_stage_open(branch, source, media_move);
        if (stage < 0 && (errno != ENOENT || media_move))
            return file_error(errno);
        if (stage >= 0 && media_stage_recover(stage, source, owner_id))
            return report(CONFIG_CONFLICT, "media_move_recovery_pending");
        if (media_move) {
            bool committed;
            if (media_file_move(stage, source, destination, base, branch, incoming_name,
                                request.destination, request.name, owner_id, &committed)) {
                if (committed)
                    return report(CONFIG_UNAVAILABLE, "media_move_sync_error");
                if (errno == ENODATA)
                    return report(CONFIG_CONFLICT, "completion_unverified");
                return file_error(errno);
            }
            json_auto_t *result = json_pack("{s:b}", "ok", true);
            return output(result);
        }
        if (stage >= 0) close(stage);
        close(source);
    }
    if (branch >= 0) close(branch);
    close(base);

    /* A timeout can kill the supervisor while its child has a syscall in
     * flight. Keep both locks in the child until the syscall has returned.
     * The state descriptor is lock-only and its root-owned 0700 directory
     * remains inaccessible to the dropped data identity.
     */
    pid_t supervisor = getpid();
    pid_t child = fork();
    if (child < 0)
        return report(CONFIG_UNAVAILABLE, "unavailable");
    if (!child) {
        int status = serve_files(share, &request, &files, supervisor);
        close(raid_lock);
        close(state);
        _exit(fflush(stdout) == EOF ? CONFIG_UNAVAILABLE : status);
    }
    close(share);
    int status = child_status(child);
    return status < 0 ? report(CONFIG_UNAVAILABLE, "unavailable") : status;
}
