#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <endian.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <jansson.h>
#include <openssl/sha.h>
#include <pwd.h>
#include <shadow.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <sys/xattr.h>
#include <syslog.h>
#include <unistd.h>
#include "file-operations.h"
#include "publication.h"
#include "samba-lifecycle.h"
#include "share-policy.h"

#ifndef STATE
#define STATE "/var/lib/revival-state"
#endif
#ifndef RUNTIME
#define RUNTIME "/run/revival-smb"
#endif
#ifndef PASSWD
#define PASSWD "/etc/passwd"
#endif
#ifndef MOUNTINFO
#define MOUNTINFO "/proc/self/mountinfo"
#endif
#ifndef STATE_CHECK
#define STATE_CHECK "/usr/sbin/revival-state"
#endif
#ifndef SAMBA
#define SAMBA "/usr/sbin/revival-smb-read-only"
#endif
#ifndef SMBPASSWD
#define SMBPASSWD "/usr/bin/smbpasswd"
#endif
#ifndef PDBEDIT
#define PDBEDIT "/usr/bin/pdbedit"
#endif
#ifndef DATA
#define DATA "/srv/revival/data"
#endif

#define ACCOUNTS "/usr/sbin/revival-accounts"
#define ACCESS_FILE "access-users.json"
#define SHARES_FILE "shares.json"
#define SHARES_ENCRYPTION "user.revival.smb-encryption"
#define SHARES_LIMIT 24576
#define SHARE_DIRECTORY_CANDIDATES 64
#define TESTPARM "/usr/bin/testparm"
#define SHARES_CONFIG "/etc/revival/smb-read-only.conf"
#define BASE RUNTIME "/access-passwd-base"
#define OVERLAY RUNTIME "/access-passwd"
#define MAX_USERS 16
#define MIN_NATIVE_UID 3000
#define MAX_NATIVE_UID 3031
#define ACCESS_LIMIT 8192
#define MAX_REQUEST 3072
#define FIRST_UID 2000

enum result { OK = 0, INVALID = 2, CONFLICT, UNAVAILABLE };

static const char *field(const json_t *object, const char *name);
static bool account_name(const char *name);
#ifndef REVIVAL_SEPARATE_TEST_VOLUME
#define PRIVATE_RAID
#endif
#include "private-shares.h"
#ifdef PRIVATE_RAID
#include "private-md.h"
#endif

struct state {
    struct private_catalog private;
    bool private_invalid;
    int directory;
    int samba;
    json_t *record;
    char share[33];
    char legacy_directory[65];
    char revision[65];
};

static int fail(enum result code, const char *reason)
{
    json_auto_t *error = json_pack("{s:s}", "error", reason);
    if (error) {
        json_dumpf(error, stdout, JSON_COMPACT);
        fputc('\n', stdout);
    }
    return code;
}

static const char *field(const json_t *object, const char *name)
{
    json_t *item = json_object_get(object, name);
    const char *text = json_string_value(item);
    return text && json_string_length(item) == strlen(text) ? text : NULL;
}

static bool account_name(const char *name)
{
    return name && name[0] >= 'a' && name[0] <= 'z' && strlen(name) <= 24 &&
        strspn(name, "abcdefghijklmnopqrstuvwxyz0123456789_-") == strlen(name) &&
        strcmp(name, "revival") && strcmp(name, "root") && strcmp(name, "nobody") &&
        strcmp(name, "guest") && strcmp(name, "administrator");
}

static bool access_mode(const char *permission)
{
    return permission && (!strcmp(permission, "read") || !strcmp(permission, "write"));
}

static bool linked_mode(const char *permission)
{
    return access_mode(permission) || (permission && !strcmp(permission, "groups"));
}

static bool inactive(json_t *account)
{
    return !linked_mode(field(account, "permission"));
}

static json_t *find_user(json_t *users, const char *name, size_t *position)
{
    size_t index;
    json_t *user;
    json_array_foreach(users, index, user) {
        const char *candidate = field(user, "name");
        if (candidate && !strcmp(name, candidate)) {
            if (position) *position = index;
            return user;
        }
    }
    return NULL;
}

static bool syncing(json_t *row)
{
    return json_is_true(json_object_get(row, "syncing"));
}

static bool valid_record(json_t *record)
{
    json_t *users = json_object_get(record, "users");
    json_t *generation = json_object_get(record, "generation");
    json_int_t version = json_integer_value(json_object_get(record, "version"));
    if (!json_is_object(record) || (version != 1 && version != 2) ||
        json_object_size(record) != (version == 1 ? 3u : 4u) ||
        !json_is_integer(generation) || json_integer_value(generation) < 0 ||
        !json_is_array(users) || json_array_size(users) > MAX_USERS)
        return false;
    size_t index;
    json_t *user;
    json_array_foreach(users, index, user) {
        const char *name = field(user, "name");
        const char *permission = field(user, "permission");
        if (!json_is_object(user) || json_object_size(user) != 3 || !account_name(name) ||
            json_integer_value(json_object_get(user, "uid")) != FIRST_UID + (json_int_t)index ||
            (!access_mode(permission) &&
             (!permission || (strcmp(permission, "revoked") && strcmp(permission, "pending")))))
            return false;
        for (size_t earlier = 0; earlier < index; earlier++)
            if (!strcmp(name, field(json_array_get(users, earlier), "name")))
                return false;
    }
    if (version == 2) {
        json_t *native = json_object_get(record, "native");
        if (!json_is_array(native) || json_array_size(native) > MAX_NATIVE_UID - MIN_NATIVE_UID + 1)
            return false;
        json_array_foreach(native, index, user) {
            const char *name = field(user, "name");
            json_int_t uid = json_integer_value(json_object_get(user, "uid"));
            if (!json_is_object(user) || json_object_size(user) != 4 || !account_name(name) ||
                uid < MIN_NATIVE_UID || uid > MAX_NATIVE_UID || !linked_mode(field(user, "permission")) ||
                !json_is_boolean(json_object_get(user, "syncing")) || find_user(users, name, NULL))
                return false;
            for (size_t earlier = 0; earlier < index; earlier++) {
                json_t *previous = json_array_get(native, earlier);
                if (!strcmp(name, field(previous, "name")) ||
                    uid == json_integer_value(json_object_get(previous, "uid")))
                    return false;
            }
        }
    }
    return true;
}

static bool file_is(int fd, mode_t type, mode_t permissions, off_t max_size)
{
    struct stat info;
    return fstat(fd, &info) == 0 && (info.st_mode & S_IFMT) == type &&
        (info.st_mode & 07777) == permissions && info.st_uid == 0 && info.st_gid == 0 &&
        (type == S_IFDIR || (info.st_nlink == 1 && info.st_size <= max_size));
}

static int guard_dir(const char *path)
{
    int fd = open(path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd >= 0 && !file_is(fd, S_IFDIR, 0700, 0)) {
        close(fd);
        return -1;
    }
    return fd;
}

static int command(char *const *args, int in, int out)
{
    pid_t pid = fork();
    if (pid == 0) {
        int null_fd = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (null_fd < 0 || dup2(in >= 0 ? in : null_fd, STDIN_FILENO) < 0 ||
            dup2(out >= 0 ? out : null_fd, STDOUT_FILENO) < 0 ||
            dup2(null_fd, STDERR_FILENO) < 0)
            _exit(127);
        char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL};
        execve(args[0], args, env);
        _exit(127);
    }
    if (pid < 0)
        return -1;
    int status;
    while (waitpid(pid, &status, 0) < 0)
        if (errno != EINTR)
            return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static bool read_share(struct state *state)
{
    strcpy(state->share, "data");
    strcpy(state->legacy_directory, ".");
    if (state->samba < 0)
        return true;
    int fd = openat(state->samba, "settings", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return errno == ENOENT;
    if (!file_is(fd, S_IFREG, 0600, 4096)) {
        close(fd);
        return false;
    }
    FILE *fp = fdopen(fd, "r");
    if (!fp) {
        close(fd);
        return false;
    }
    char line[4097];
    bool found = false, directory_found = false, valid = true;
    while (fgets(line, sizeof(line), fp)) {
        if (!strncmp(line, "share_name\t", 11)) {
            char *name = line + 11;
            size_t length = strcspn(name, "\n");
            const char *accepted = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-";
            if (found || length == 0 || length > 32 || name[length] != '\n' ||
                strspn(name, accepted) != length) {
                valid = false;
                break;
            }
            memcpy(state->share, name, length);
            state->share[length] = '\0';
            found = true;
        } else if (!strncmp(line, "share_directory\t", 16)) {
            char *directory = line + 16;
            char *end = strchr(directory, '\n');
            if (directory_found || !end) {
                valid = false;
                break;
            }
            *end = '\0';
            if (strcmp(directory, ".") && !share_policy_directory_name(directory)) {
                valid = false;
                break;
            }
            strcpy(state->legacy_directory, directory);
            directory_found = true;
        }
    }
    valid = valid && !ferror(fp);
    fclose(fp);
    return valid && found;
}

static bool load(struct state *state, int locks)
{
    state->directory = state->samba = -1;
    char *const args[] = {STATE_CHECK, "require", NULL};
    if (command(args, -1, -1) != 0)
        return false;
    state->directory = guard_dir(STATE);
    if (state->directory < 0 || (locks && flock(state->directory, locks | LOCK_NB) != 0))
        return false;
    state->samba = openat(state->directory, "samba", O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (state->samba < 0 && errno != ENOENT)
        return false;
    if (state->samba >= 0 && !file_is(state->samba, S_IFDIR, 0700, 0))
        return false;
    int fd = state->samba < 0 ? -1 :
        openat(state->samba, ACCESS_FILE, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) {
        if (state->samba >= 0 && errno != ENOENT)
            return false;
        state->record = json_pack("{s:i,s:i,s:[]}", "version", 1, "generation", 0, "users");
    } else {
        if (file_is(fd, S_IFREG, 0600, ACCESS_LIMIT))
            state->record = json_loadfd(fd, JSON_REJECT_DUPLICATES, NULL);
        close(fd);
    }
    if (!valid_record(state->record) || !read_share(state))
        return false;
    json_auto_t *combined = json_pack("[s,O]", state->share, state->record);
    char *encoded = json_dumps(combined, JSON_COMPACT | JSON_SORT_KEYS | JSON_ENSURE_ASCII);
    if (!encoded)
        return false;
    unsigned char digest[SHA256_DIGEST_LENGTH];
    SHA256((unsigned char *)encoded, strlen(encoded), digest);
    free(encoded);
    for (size_t index = 0; index < sizeof(digest); index++)
        snprintf(state->revision + 2 * index, 3, "%02x", digest[index]);
    return true;
}

static bool write_record(struct state *state)
{
    json_int_t generation = json_integer_value(json_object_get(state->record, "generation"));
    if (generation >= 9007199254740990LL ||
        json_object_set_new(state->record, "generation", json_integer(generation + 1)) != 0)
        return false;
    char temporary[] = STATE "/samba/.access.XXXXXX";
    int fd = mkostemp(temporary, O_CLOEXEC);
    if (fd < 0)
        return false;
    bool wrote = json_dumpfd(state->record, fd, JSON_SORT_KEYS | JSON_COMPACT) == 0 && fsync(fd) == 0;
    if (close(fd) != 0)
        wrote = false;
    if (wrote)
        wrote = rename(temporary, STATE "/samba/" ACCESS_FILE) == 0 && fsync(state->samba) == 0;
    if (!wrote)
        unlink(temporary);
    return wrote;
}

static int passwd_mounts(const char *target)
{
    FILE *fp = fopen(MOUNTINFO, "re");
    if (!fp)
        return -1;
    char *line = NULL;
    size_t capacity = 0;
    int count = 0;
    while (getline(&line, &capacity, fp) >= 0) {
        char *position = NULL;
        char *part = strtok_r(line, " ", &position);
        for (int column = 1; column < 5 && part; column++)
            part = strtok_r(NULL, " ", &position);
        if (part && !strcmp(part, target))
            count++;
    }
    if (ferror(fp))
        count = -1;
    free(line);
    fclose(fp);
    return count;
}

static bool matching_overlay(int count)
{
    struct stat expected, observed;
    if (count == 0)
        return true;
    return count == 1 && lstat(OVERLAY, &expected) == 0 && lstat(PASSWD, &observed) == 0 &&
        S_ISREG(expected.st_mode) && expected.st_uid == 0 && expected.st_gid == 0 &&
        (expected.st_mode & 07777) == 0644 && expected.st_nlink == 1 &&
        expected.st_ino == observed.st_ino && expected.st_dev == observed.st_dev;
}

static int base_passwd(void)
{
    int root = guard_dir(RUNTIME);
    if (root < 0)
        return -1;
    close(root);
    int count = passwd_mounts(PASSWD);
    if (!matching_overlay(count))
        return -1;
    // Before the first bind the original account file already serves as base.
    const char *path = count ? BASE : PASSWD;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd >= 0 && !file_is(fd, S_IFREG, count ? 0600 : 0644, 32768)) {
        close(fd);
        return -1;
    }
    return fd;
}

static bool check_collisions(int fd, json_t *users)
{
    int duplicate = dup(fd);
    FILE *fp = duplicate < 0 ? NULL : fdopen(duplicate, "r");
    if (!fp) {
        if (duplicate >= 0)
            close(duplicate);
        return false;
    }
    struct passwd *pw;
    bool owner = false, valid = true;
    while ((pw = fgetpwent(fp))) {
        if (!strcmp(pw->pw_name, "revival") && pw->pw_uid != 0)
            owner = true;
        size_t index;
        json_t *user;
        json_array_foreach(users, index, user)
            if (!strcasecmp(pw->pw_name, field(user, "name")) ||
                pw->pw_uid == (uid_t)json_integer_value(json_object_get(user, "uid")))
                valid = false;
    }
    fclose(fp);
    return owner && valid && lseek(fd, 0, SEEK_SET) == 0;
}

static bool compose_passwd(json_t *users)
{
    int fd = base_passwd();
    if (fd < 0)
        return false;
    char original[32769];
    struct stat base_info;
    ssize_t size = fstat(fd, &base_info) == 0 && check_collisions(fd, users) ?
        read(fd, original, sizeof(original)) : -1;
    close(fd);
    if (size < 1 || size >= (ssize_t)sizeof(original) ||
        size != base_info.st_size || original[size - 1] != '\n')
        return false;

    int count = passwd_mounts(PASSWD);
    if (!matching_overlay(count))
        return false;
    if (!count) {
        char saved_base[] = BASE ".XXXXXX";
        int base = mkostemp(saved_base, O_CLOEXEC);
        if (base < 0)
            return false;
        bool saved = write(base, original, size) == size;
        if (close(base) != 0)
            saved = false;
        if (!saved || rename(saved_base, BASE) != 0) {
            unlink(saved_base);
            return false;
        }
    }

    char temporary[] = RUNTIME "/access-passwd.XXXXXX";
    int output = mkostemp(temporary, O_CLOEXEC);
    if (output < 0)
        return false;
    char *const managed[] = {ACCOUNTS, "--append-passwd", NULL};
    bool valid = write(output, original, size) == size && command(managed, -1, output) == 0;
    size_t index;
    json_t *user;
    json_array_foreach(users, index, user)
        if (!inactive(user) && dprintf(output, "%s:!:%zu:65534:Revival SMB:/:/bin/false\n",
                                    field(user, "name"), FIRST_UID + index) < 0)
            valid = false;
    if (fchmod(output, 0644) != 0 || close(output) != 0)
        valid = false;
    if (valid && count && umount2(PASSWD, 0) != 0)
        valid = false;
    if (valid && rename(temporary, OVERLAY) == 0 &&
        mount(OVERLAY, PASSWD, NULL, MS_BIND, NULL) == 0) {
        if (mount(NULL, PASSWD, NULL, MS_BIND | MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL) == 0)
            return true;
        umount2(PASSWD, 0);
    }
    unlink(temporary);
    return false;
}

static bool install_passwd(json_t *users)
{
    int dir = publication_dir(true);
    int lock = dir < 0 ? -1 : publication_lock(dir, true);
    bool okay = lock >= 0 && invalidate_publication(dir) && compose_passwd(users);
    if (okay) {
        int inherited = fcntl(lock, F_DUPFD, 20);
        char descriptor[16];
        snprintf(descriptor, sizeof(descriptor), "%d", inherited);
        char *const attest[] = {ACCOUNTS, "--record-published", descriptor, NULL};
        okay = inherited >= 0 && command(attest, -1, -1) == 0;
        if (inherited >= 0) close(inherited);
    }
    if (lock >= 0) close(lock);
    if (dir >= 0) close(dir);
    return okay;
}

static bool native_identity(const char *name, uid_t expected)
{
    struct passwd *pw = getpwnam(name);
    return pw && pw->pw_uid == expected && expected >= MIN_NATIVE_UID && expected <= MAX_NATIVE_UID &&
        pw->pw_gid == 65534 && !strcmp(pw->pw_shell, "/bin/false");
}

static bool native_unlocked(const char *name)
{
    const struct spwd *shadow = getspnam(name);
    return shadow && shadow->sp_pwdp[0] == '$';
}

static bool granted(json_t *row, bool native)
{
    return !inactive(row) && (!native || (!syncing(row) && native_identity(field(row, "name"),
        (uid_t)json_integer_value(json_object_get(row, "uid")))));
}

/* Keep the permission document readable by older signed roots. The bitmap
 * belongs to the same inode and commits with it. Bit zero is the main share. */
static bool read_share_encryption(int fd, json_t *record)
{
    uint32_t optional = 0;
    ssize_t size = fgetxattr(fd, SHARES_ENCRYPTION, &optional, sizeof(optional));
    if (size < 0)
        return errno == ENODATA || errno == ENOTSUP;
    optional = le32toh(optional);
    json_t *shares = json_object_get(record, "shares");
    size_t count = json_array_size(shares);
    if (size != sizeof(optional) || count > SHARE_POLICY_MAX_SHARES || optional >> (count + 1))
        return false;
    if ((optional & 1u) && json_object_set_new(record, "primary_encryption", json_string("if_required")))
        return false;
    for (size_t index = 0; index < count; index++)
        if ((optional & (2u << index)) &&
            json_object_set_new(json_array_get(shares, index), "encryption", json_string("if_required")))
            return false;
    return true;
}

/* Older releases may replace or unlink shares.json. Keep the two policies
 * independent, under the same state and service locks. Never overwrite an
 * unreadable catalog or block ordinary service due to its contents. */
static bool load_private(struct state *state)
{
    state->private = (struct private_catalog){0};
    if (state->samba < 0) return true;
    int fd = openat(state->samba, PRIVATE_SHARES_FILE,
        O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return errno == ENOENT;
    struct private_catalog catalog = {0};
    bool valid = file_is(fd, S_IFREG, 0600, PRIVATE_BYTES) && private_load(fd, &catalog);
    close(fd);
    if (valid) state->private = catalog;
    return valid;
}

static bool store_private(const struct state *state)
{
    if (state->samba < 0 || state->private_invalid) return false;
    if (!state->private.count)
        return !unlinkat(state->samba, PRIVATE_SHARES_FILE, 0) && !fsync(state->samba);
    char tmp[] = STATE "/samba/.private-areas.XXXXXX";
    int fd = mkostemp(tmp, O_CLOEXEC);
    if (fd < 0) return false;
    bool valid = private_store(fd, &state->private) && fsync(fd) == 0;
    if (close(fd)) valid = false;
    if (valid) valid = !renameat(AT_FDCWD, tmp, state->samba, PRIVATE_SHARES_FILE);
    if (!valid) unlink(tmp);
    return valid && !fsync(state->samba);
}

static json_t *read_shares(struct state *state)
{
    state->private_invalid = !load_private(state);
    int fd = state->samba < 0 ? -1 : openat(state->samba, SHARES_FILE,
        O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return state->samba < 0 || errno == ENOENT ?
            json_pack("{s:i,s:[]}", "version", 1, "shares") : NULL;
    json_t *record = file_is(fd, S_IFREG, 0600, SHARES_LIMIT) ?
        json_loadfd(fd, JSON_REJECT_DUPLICATES, NULL) : NULL;
    if (record && !read_share_encryption(fd, record)) {
        json_decref(record);
        record = NULL;
    }
    close(fd);
    return record;
}

static int shared_publication_lock(void)
{
    int directory = publication_dir(false);
    if (directory < 0)
        return -1;
    int lock = publication_lock(directory, false);
    close(directory);
    return lock;
}

static int verified_publication(void)
{
    int lock = shared_publication_lock();
    char *const args[] = {ACCOUNTS, "--published", NULL};
    if (lock >= 0 && command(args, -1, -1) != 0) {
        close(lock);
        return -1;
    }
    return lock;
}

static bool md_device(dev_t device)
{
    FILE *fd = fopen("/sys/class/block/md0/dev", "re");
    if (!fd)
        return false;
    unsigned int major_id, minor_id;
    bool valid = fscanf(fd, "%u:%u", &major_id, &minor_id) == 2 &&
                 major(device) == major_id && minor(device) == minor_id;
    fclose(fd);
    return valid;
}

static int data_directory(void)
{
    int fd = open(DATA, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    struct stat expected;
    if (fd < 0)
        return -1;
    if (fstat(fd, &expected) != 0 || !md_device(expected.st_dev)) {
        close(fd);
        return -1;
    }
    FILE *mounts = fopen(MOUNTINFO, "re");
    if (!mounts) {
        close(fd);
        return -1;
    }
    char *line = NULL;
    size_t capacity = 0;
    unsigned int matches = 0, valid = 0;
    while (getline(&line, &capacity, mounts) >= 0) {
        char *save;
        const char *column = strtok_r(line, " ", &save);
        for (unsigned int index = 1; index < 3 && column; index++)
            column = strtok_r(NULL, " ", &save);
        const char *root = strtok_r(NULL, " ", &save);
        const char *mountpoint = strtok_r(NULL, " ", &save);
        if (!column || !root || !mountpoint || strcmp(mountpoint, DATA))
            continue;
        matches++;
        if (strcmp(root, "/"))
            continue;
        const char *filesystem = strstr(save, " - ext4 ");
        unsigned int major_id, minor_id;
        if (filesystem && sscanf(column, "%u:%u", &major_id, &minor_id) == 2 &&
            major(expected.st_dev) == major_id && minor(expected.st_dev) == minor_id)
            valid++;
    }
    bool okay = !ferror(mounts) && valid == 1 && matches == 1;
    free(line);
    fclose(mounts);
    if (!okay) {
        close(fd);
        return -1;
    }
    return fd;
}

/* Mountinfo escapes spaces in mountpoints. Policy names disallow backslashes. */
#ifdef PRIVATE_RAID
/* Only smbd sets this group, and only on an admitted private tree.
 * No normal login, package or NFS identity should ever be a member. */
static bool private_traversal_identity(void)
{
    struct group *group = getgrgid(PRIVATE_MD_GID);
    if (!group || strcmp(group->gr_name, "_rvprivate") || !group->gr_mem || group->gr_mem[0])
        return false;
    group = getgrnam("_rvprivate");
    if (!group || group->gr_gid != PRIVATE_MD_GID || !group->gr_mem || group->gr_mem[0])
        return false;
    FILE *stream = fopen(PASSWD, "re");
    if (!stream) return false;
    struct passwd *entry;
    while ((entry = fgetpwent(stream)) && entry->pw_gid != PRIVATE_MD_GID) {}
    bool clean = !entry && feof(stream) && !ferror(stream);
    fclose(stream);
    return clean;
}

static int private_volume_open(bool write)
{
    if (!initial_mount_namespace()) return -1;
    int data = data_directory();
    if (data < 0) return -1;
    int fd = private_md_checked(data, false, write);
    close(data);
    if (fd >= 0 && !private_traversal_identity()) {
        close(fd);
        return -1;
    }
    return fd;
}
#endif

static bool mount_subtree_clear(const char *directory)
{
    char prefix[sizeof(DATA) + 4 * SHARE_POLICY_MAX_PATH];
    char *cursor = stpcpy(prefix, DATA "/");
    for (const char *character = directory; *character; character++)
        if (*character == ' ')
            cursor = stpcpy(cursor, "\\040");
        else
            *cursor++ = *character;
    *cursor = '\0';
    const size_t length = (size_t)(cursor - prefix);
    FILE *mounts = fopen(MOUNTINFO, "re");
    if (!mounts)
        return false;
    char *line = NULL;
    size_t capacity = 0;
    bool clear = true;
    while (getline(&line, &capacity, mounts) >= 0) {
        char *save;
        const char *part = strtok_r(line, " ", &save);
        for (unsigned int index = 1; index < 5 && part; index++)
            part = strtok_r(NULL, " ", &save);
        if (!part || (!strncmp(part, prefix, length) && (part[length] == '\0' || part[length] == '/'))) {
            clear = false;
            break;
        }
    }
    clear = clear && !ferror(mounts);
    free(line);
    fclose(mounts);
    return clear;
}

static bool safe_directory(int data, const char *name)
{
    if (data < 0 || !share_policy_directory_path(name))
        return false;
    int directory = revival_files_open_directory(data, name);
    if (directory < 0)
        return false;
    close(directory);
    return mount_subtree_clear(name);
}

static bool policy_directories_exist(const struct state *state, const struct share_policy *policy,
                                     const struct share_policy *previous, bool require_all)
{
    if (!policy->count)
        return true;
    int data = data_directory();
    bool valid = data >= 0 && (!strcmp(state->legacy_directory, ".") || safe_directory(data, state->legacy_directory));
    for (size_t index = 0; valid && (require_all || previous) && index < policy->count; index++) {
        const struct share_entry *share = &policy->shares[index];
        const struct share_entry *old = previous ? share_policy_find(previous, share->name) : NULL;
        valid = (old && !strcmp(old->directory, share->directory)) || safe_directory(data, share->directory);
    }
    if (data >= 0)
        close(data);
    return valid;
}

/* The caller checks identity and, for group rules, the publication
 * and native credentials. A NULL share selects the individual policy. */
static enum share_permission smb_permission(json_t *user, const struct share_entry *share)
{
    if (share)
        return share_policy_permission(share, field(user, "name"));
    const char *mode = field(user, "permission");
    if (!access_mode(mode))
        return SHARE_NONE;
    return !strcmp(mode, "write") ? SHARE_WRITE : SHARE_READ;
}

#include "private-publication.h"

static void emit_group_users(FILE *fp, const json_t *users, const struct share_entry *share, bool writable)
{
    fprintf(fp, "\n    valid users = revival");
    size_t row;
    json_t *user;
    const char *readers[MAX_NATIVE_UID - MIN_NATIVE_UID + 1];
    size_t reader_count = 0;
    json_array_foreach(users, row, user) {
        const char *name = field(user, "name");
        if (!granted(user, true) || !native_unlocked(name))
            continue;
        enum share_permission permission = smb_permission(user, share);
        if (permission == SHARE_NONE)
            continue;
        fprintf(fp, ", %s", name);
        if (writable && permission == SHARE_READ)
            readers[reader_count++] = name;
    }
    if (reader_count) {
        fprintf(fp, "\n    read list = %s", readers[0]);
        for (size_t reader = 1; reader < reader_count; reader++)
            fprintf(fp, ", %s", readers[reader]);
    }
    fputc('\n', fp);
}

static bool emit_groups(FILE *fp, const struct state *state, const struct share_policy *policy,
                        bool writable, bool report_missing)
{
    if (!policy->primary_by_group && !policy->count && !state->private.count)
        return true;
    int data = policy->count ? data_directory() : -1;
    if (policy->count && data < 0)
        return false;
    int lock = verified_publication();
    const json_t *users = lock < 0 ? NULL : json_object_get(state->record, "native");
    if (policy->primary_by_group) {
        fputs("\n    force user = revival", fp);
        emit_group_users(fp, users, &policy->primary, writable);
    }
    for (size_t index = 0; index < policy->count; index++) {
        const struct share_entry *share = &policy->shares[index];
        if (!safe_directory(data, share->directory)) {
            if (report_missing)
                syslog(LOG_WARNING, "Revival Samba excluded unavailable share %s at %s", share->name, share->directory);
            continue;
        }
        fprintf(fp, "\n[%s]\n    path = %s/%s\n    server smb encrypt = %s\n    guest ok = no\n    follow symlinks = no\n"
                    "    wide links = no\n    force user = revival\n    read only = %s",
                share->name, DATA, share->directory, share->encryption_optional ? "if_required" : "required",
                writable ? "no" : "yes");
        emit_group_users(fp, users, share, writable);
    }
    bool valid = lock < 0 || emit_private(fp, state, writable);
    if (lock >= 0)
        close(lock);
    if (data >= 0)
        close(data);
    return valid && !ferror(fp);
}

static bool write_config(struct state *state, const char *config, bool writable,
                         const struct share_policy *policy)
{
    int fd = open(config, O_WRONLY | O_APPEND | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return false;
    if (!file_is(fd, S_IFREG, 0600, 8192)) {
        close(fd);
        return false;
    }
    FILE *fp = fdopen(fd, "a");
    if (!fp) {
        close(fd);
        return false;
    }
    if (policy->primary.encryption_optional)
        fputs("\n    server smb encrypt = if_required\n", fp);
    if (policy->primary_by_group) {
        bool valid = emit_groups(fp, state, policy, writable, true);
        return fclose(fp) == 0 && valid;
    }
    json_t *groups[] = {json_object_get(state->record, "users"), json_object_get(state->record, "native")};
    fprintf(fp, "\n    valid users = revival");
    bool has_user = false;
    for (size_t group = 0; group < 2; group++) {
        size_t index;
        json_t *user;
        json_array_foreach(groups[group], index, user) {
            if (smb_permission(user, NULL) != SHARE_NONE && granted(user, group != 0)) {
                fprintf(fp, ", %s", field(user, "name"));
                has_user = true;
            }
        }
    }
    if (has_user) {
        fprintf(fp, "\n    force user = revival\n    read list =");
        bool first = true;
        for (size_t group = 0; group < 2; group++) {
            size_t index;
            json_t *user;
            json_array_foreach(groups[group], index, user) {
                if (granted(user, group != 0) && smb_permission(user, NULL) == SHARE_READ) {
                    fprintf(fp, "%s%s", first ? " " : ", ", field(user, "name"));
                    first = false;
                }
            }
        }
    }
    fprintf(fp, "\n");
    bool valid = !ferror(fp) && emit_groups(fp, state, policy, writable, true);
    return fclose(fp) == 0 && valid;
}

static bool password_ok(const char *password, size_t length)
{
    if (!password || length < 12 || length > 128)
        return false;
    for (size_t index = 0; index < length; index++)
        if (password[index] < 32 || password[index] > 126)
            return false;
    return true;
}

static int request_op(struct state *state, const char *action, json_t *body,
                      json_t **existing, bool *linked)
{
    const char *revision = field(body, "revision");
    const char *name = field(body, "name");
    bool create = !strcmp(action, "create");
    bool changes_access = !strcmp(action, "permission") || create;
    bool changes_password = !strcmp(action, "password") || create;
    json_t *password = json_object_get(body, "password");
    json_t *identity = json_object_get(body, "identity");
    bool native = identity && create && field(body, "identity") && !strcmp(field(body, "identity"), "linux");
    if (!json_is_object(body) || json_object_size(body) != 2u + changes_access + changes_password + native ||
        !account_name(name) || !revision || strlen(revision) != 64 ||
        strspn(revision, "0123456789abcdef") != 64 || (identity && !native) ||
        (changes_access && !linked_mode(field(body, "permission"))) ||
        (changes_password && !password_ok(json_string_value(password), json_string_length(password))))
        return INVALID;
    if (strcmp(revision, state->revision))
        return CONFLICT;

    json_t *users = json_object_get(state->record, "users");
    json_t *legacy = find_user(users, name, NULL);
    json_t *current = find_user(json_object_get(state->record, "native"), name, NULL);
    *linked = current != NULL || native;
    *existing = current ? current : legacy;
    if (changes_access && !*linked && !access_mode(field(body, "permission")))
        return INVALID;
    if (create) {
        if (current || (legacy && (native || !inactive(legacy))))
            return CONFLICT;
        if (native) {
            struct passwd *pw = getpwnam(name);
            return pw && native_identity(name, pw->pw_uid) ? OK : CONFLICT;
        }
        char *const managed[] = {ACCOUNTS, "--reserved", (char *)name, NULL};
        if (!legacy && (!strcmp(name, "revival-admin") || getpwnam(name) || command(managed, -1, -1) != 1))
            return INVALID;
        if (!legacy && json_array_size(users) >= MAX_USERS)
            return UNAVAILABLE;
    } else if (current ? (!strcmp(action, "password") || (syncing(current) && strcmp(action, "revoke"))) :
                         (!legacy || inactive(legacy))) {
        return CONFLICT;
    }
    return OK;
}

static bool native_collision(const char *config, const char *name, bool *found)
{
    int output = memfd_create("samba-account-list", MFD_CLOEXEC);
    if (output < 0)
        return false;
    char *const args[] = {PDBEDIT, "-s", (char *)config, "-L", NULL};
    bool valid = command(args, -1, output) == 0 && lseek(output, 0, SEEK_SET) == 0;
    FILE *fp = valid ? fdopen(output, "r") : NULL;
    if (!fp) {
        close(output);
        return false;
    }
    char line[512];
    *found = false;
    while (fgets(line, sizeof(line), fp)) {
        char *separator = strchr(line, ':');
        if (!separator || !strchr(separator, '\n')) {
            valid = false;
            break;
        }
        *separator = '\0';
        if (!strcasecmp(line, name))
            *found = true;
    }
    valid = valid && !ferror(fp);
    fclose(fp);
    return valid;
}

static int migration_name(struct state *state, const char *name)
{
    if (state->samba < 0) return 1;
    int private = openat(state->samba, "private", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (private < 0) return errno == ENOENT ? 1 : UNAVAILABLE;
    if (!file_is(private, S_IFDIR, 0700, 0)) {
        close(private);
        return UNAVAILABLE;
    }
    int input = openat(private, "passdb.tdb", O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    int open_error = errno;
    close(private);
    if (input < 0) return open_error == ENOENT ? 1 : UNAVAILABLE;
    struct stat before, after;
    char temporary[] = "/run/revival-passdb-probe.XXXXXX";
    if (!file_is(input, S_IFREG, 0600, 16 * 1024 * 1024) ||
        fstat(input, &before) != 0 || before.st_size <= 0 || !mkdtemp(temporary)) {
        close(input);
        return UNAVAILABLE;
    }
    char copy[sizeof(temporary) + sizeof("/passdb.tdb")];
    char configuration[sizeof(temporary) + sizeof("/smb.conf")];
    snprintf(copy, sizeof(copy), "%s/passdb.tdb", temporary);
    snprintf(configuration, sizeof(configuration), "%s/smb.conf", temporary);
    int output = open(copy, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    bool valid = output >= 0;
    off_t remaining = before.st_size;
    char bytes[4096];
    while (valid && remaining > 0) {
        size_t count = remaining > (off_t)sizeof(bytes) ? sizeof(bytes) : (size_t)remaining;
        ssize_t read_bytes = read(input, bytes, count);
        valid = read_bytes > 0 && write(output, bytes, (size_t)read_bytes) == read_bytes;
        if (valid) remaining -= read_bytes;
    }
    explicit_bzero(bytes, sizeof(bytes));
    if (output >= 0 && close(output) != 0) valid = false;
    valid = valid && fstat(input, &after) == 0 && before.st_size == after.st_size &&
        before.st_ctim.tv_sec == after.st_ctim.tv_sec && before.st_ctim.tv_nsec == after.st_ctim.tv_nsec;
    close(input);
    int config = valid ? open(configuration, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600) : -1;
    valid = config >= 0 && dprintf(config, "[global]\nprivate dir = %s\nstate directory = %s\n"
                                   "lock directory = %s\ncache directory = %s\npassdb backend = tdbsam:%s\n",
                                   temporary, temporary, temporary, temporary, copy) > 0;
    if (config >= 0 && close(config) != 0) valid = false;
    bool found = false;
    if (valid) valid = native_collision(configuration, name, &found);
    char *const cleanup[] = {"/bin/busybox", "rm", "-r", "--", temporary, NULL};
    if (command(cleanup, -1, -1) != 0) valid = false;
    return valid ? (found ? 0 : 1) : UNAVAILABLE;
}

static bool password_native(const char *config, const char *name, const char *op,
                            const char *password)
{
    int fd = -1;
    if (password) {
        fd = memfd_create("samba-password", MFD_CLOEXEC);
        if (fd < 0)
            return false;
        if (dprintf(fd, "%s\n%s\n", password, password) < 0 || lseek(fd, 0, SEEK_SET) < 0) {
            close(fd);
            return false;
        }
    }
    char *const args[] = {SMBPASSWD, "-c", (char *)config, "-s",
                          (char *)(op ? op : name), (char *)(op ? name : NULL), NULL};
    bool updated = command(args, fd, -1) == 0;
    if (fd >= 0)
        close(fd);
    return updated;
}

static int verify_linux_password(const char *name, const char *password)
{
    int input = memfd_create("revival-smb-existing-password", MFD_CLOEXEC);
    if (input < 0)
        return UNAVAILABLE;
    char *const args[] = {ACCOUNTS, "--verify-smb", (char *)name, NULL};
    int result = dprintf(input, "%s", password) > 0 && lseek(input, 0, SEEK_SET) == 0 ?
        command(args, input, -1) : UNAVAILABLE;
    close(input);
    return result == OK ? OK : result == CONFLICT ? CONFLICT : UNAVAILABLE;
}

static bool mark_link(struct state *state, json_t *entry, bool suspended)
{
    return json_object_set_new(entry, "syncing", json_boolean(suspended)) == 0 && write_record(state);
}

static int apply_link(struct state *state, const char *action, json_t *body,
                      const char *config, json_t *entry, bool found)
{
    const char *name = field(body, "name");
    json_t *links = json_object_get(state->record, "native");
    if (!strcmp(action, "create")) {
        if (found)
            return CONFLICT;
        int verified = verify_linux_password(name, field(body, "password"));
        if (verified != OK)
            return verified;
        struct passwd *pw = getpwnam(name);
        if (!pw)
            return CONFLICT;
        if (!links) {
            if (json_object_set_new(state->record, "native", json_array()) != 0 ||
                json_object_set_new(state->record, "version", json_integer(2)) != 0)
                return UNAVAILABLE;
            links = json_object_get(state->record, "native");
        }
        entry = json_pack("{s:s,s:i,s:s,s:b}", "name", name, "uid", (int)pw->pw_uid,
                          "permission", field(body, "permission"), "syncing", 1);
        if (!entry || json_array_append_new(links, entry) != 0 || !write_record(state) ||
            !password_native(config, name, "-a", field(body, "password")) || syncfs(state->directory) != 0)
            return UNAVAILABLE;
        return mark_link(state, entry, false) ? OK : UNAVAILABLE;
    }
    if (!strcmp(action, "permission")) {
        if (!found || !granted(entry, true))
            return CONFLICT;
        return json_object_set_new(entry, "permission", json_string(field(body, "permission"))) == 0 &&
            write_record(state) ? OK : UNAVAILABLE;
    }
    if (!strcmp(action, "revoke")) {
        size_t index;
        if (find_user(links, name, &index) != entry || !mark_link(state, entry, true) ||
            (found && !password_native(config, name, "-x", NULL)) || syncfs(state->directory) != 0)
            return UNAVAILABLE;
        if (json_array_remove(links, index) != 0)
            return UNAVAILABLE;
        if (json_array_size(links) == 0 && (json_object_del(state->record, "native") != 0 ||
            json_object_set_new(state->record, "version", json_integer(1)) != 0))
            return UNAVAILABLE;
        return write_record(state) ? OK : UNAVAILABLE;
    }
    return CONFLICT;
}

static int sync_native(struct state *state, json_t *body, const char *config, const char *descriptor)
{
    const char *name = field(body, "name");
    const char *revision = field(body, "revision");
    const char *password = field(body, "password");
    if (account_state_delegate(state->directory, descriptor) < 0 || !json_is_object(body) ||
        json_object_size(body) != 3 || !account_name(name) || !revision || strlen(revision) != 64 ||
        strspn(revision, "0123456789abcdef") != 64 || !password_ok(password, password ? strlen(password) : 0))
        return INVALID;
    json_t *entry = find_user(json_object_get(state->record, "native"), name, NULL);
    if (!entry || !native_identity(name, (uid_t)json_integer_value(json_object_get(entry, "uid"))))
        return CONFLICT;
    bool found;
    if (state->samba < 0 || !native_collision(config, name, &found))
        return UNAVAILABLE;

    /* The admission record is durable before either credential changes.
     * Only a completed shadow publication and durable passdb re-admit the user. */
    if (!syncing(entry) && !mark_link(state, entry, true))
        return UNAVAILABLE;
    int input = memfd_create("revival-smb-shadow-update", MFD_CLOEXEC);
    char *const args[] = {ACCOUNTS, "--commit-smb-password", (char *)descriptor, NULL};
    bool done = input >= 0 && json_dumpfd(body, input, JSON_COMPACT) == 0 && lseek(input, 0, SEEK_SET) == 0 &&
        password_native(config, name, found ? NULL : "-a", password) && syncfs(state->directory) == 0 &&
        command(args, input, -1) == 0 && mark_link(state, entry, false);
    if (input >= 0) close(input);
    return done ? OK : UNAVAILABLE;
}

static int apply(struct state *state, const char *action, json_t *body, const char *config)
{
    json_t *existing;
    bool linked;
    int checked = request_op(state, action, body, &existing, &linked);
    if (checked != OK)
        return checked;
    json_t *users = json_object_get(state->record, "users");
    const char *name = field(body, "name");
    const char *desired = field(body, "permission");
    const char *password = field(body, "password");
    bool create = !strcmp(action, "create");
    bool revoke = !strcmp(action, "revoke");
    bool found = false;
    if (state->samba < 0 || !native_collision(config, name, &found))
        return UNAVAILABLE;
    if (linked)
        return apply_link(state, action, body, config, existing, found);
    if (create && !existing && found)
        return CONFLICT;
    if (!create && !found && !revoke)
        return CONFLICT;

    json_auto_t *before = json_deep_copy(users);
    if (!before)
        return UNAVAILABLE;
    if (create && !existing) {
        const json_int_t uid = FIRST_UID + (json_int_t)json_array_size(users);
        json_t *entry = json_pack("{s:s,s:I,s:s}", "name", name, "uid", uid,
                                  "permission", "pending");
        if (json_array_append_new(users, entry) != 0)
            return UNAVAILABLE;
        existing = entry;
        // Reserve the identity without admitting it to the share. If the
        // machine stops between the TDB write and the policy commit, the
        // owner may retry with the same reserved identity.
        if (!write_record(state))
            return UNAVAILABLE;
    }
    if ((create || !strcmp(action, "permission")) &&
        json_object_set_new(existing, "permission", json_string(desired)) != 0) {
        return UNAVAILABLE;
    }
    if ((password || revoke) && !install_passwd(revoke ? before : users))
        return UNAVAILABLE;
    if (create && !password_native(config, name, "-a", password)) {
        install_passwd(before);
        return UNAVAILABLE;
    }
    if (!create && password && !password_native(config, name, NULL, password))
        return UNAVAILABLE;
    if (revoke) {
        if (found && !password_native(config, name, "-x", NULL))
            return UNAVAILABLE;
        if (json_object_set_new(existing, "permission", json_string("revoked")) != 0)
            return UNAVAILABLE;
    }

    if (syncfs(state->directory) != 0 || !write_record(state)) {
        install_passwd(before);
        return UNAVAILABLE;
    }
    if (revoke && !install_passwd(users))
        return UNAVAILABLE;
    return OK;
}

static bool identity_json(json_t *item, const char *name, uid_t expected, bool include_groups)
{
    struct passwd *pw = getpwnam(name);
    if (!pw || pw->pw_uid != expected)
        return true;
    if (json_object_set_new(item, "uid", json_integer(pw->pw_uid)) != 0 ||
        json_object_set_new(item, "gid", json_integer(pw->pw_gid)) != 0)
        return false;
    if (!include_groups)
        return true;
    gid_t memberships[32];
    int count = sizeof(memberships) / sizeof(*memberships);
    if (getgrouplist(name, pw->pw_gid, memberships, &count) >= 0) {
        json_t *effective = json_array();
        if (!effective)
            return false;
        for (int i = 0; i < count; i++) {
            struct group *group = getgrgid(memberships[i]);
            if (group)
                json_array_append_new(effective, json_string(group->gr_name));
        }
        return json_object_set_new(item, "groups", effective) == 0;
    }
    return true;
}

static json_t *linux_candidates(struct state *state, bool *published)
{
    *published = false;
    json_t *list = json_array();
    if (!list)
        return NULL;
    json_t *legacy = json_object_get(state->record, "users");
    json_t *links = json_object_get(state->record, "native");
    int output = memfd_create("revival-smb-native-identities", MFD_CLOEXEC);
    char *const args[] = {ACCOUNTS, "get", NULL};
    json_auto_t *native = output >= 0 && command(args, -1, output) == 0 && lseek(output, 0, SEEK_SET) == 0 ?
        json_loadfd(output, JSON_REJECT_DUPLICATES, NULL) : NULL;
    if (output >= 0) close(output);
    *published = json_is_true(json_object_get(native, "published"));
    if (*published) {
        size_t index;
        json_t *user;
        json_array_foreach(json_object_get(native, "users"), index, user) {
            const char *name = field(user, "name");
            json_int_t uid = json_integer_value(json_object_get(user, "uid"));
            if (account_name(name) && json_is_true(json_object_get(user, "password_configured")) &&
                native_identity(name, (uid_t)uid) && !find_user(legacy, name, NULL) && !find_user(links, name, NULL))
                json_array_append_new(list, json_pack("{s:s,s:I}", "name", name, "uid", uid));
        }
    }
    return list;
}

static int active_samba_mode(char mode[12], char *descriptor);

static bool data_write_allowed(void)
{
    char *const mount_status[] = {"/usr/sbin/revival-raid-read-write", "cached-status", NULL};
    return command(mount_status, -1, -1) == 0;
}

#ifdef PRIVATE_RAID
/* Initial provisioning is an explicit offline operation, never a GET side
 * effect. This command is not exposed through the management broker. */
static int prepare_private(const struct state *state, bool reconcile)
{
    struct stat status;
    /* The storage coordinator holds the service locks across exec. */
    struct stat expected, delegated;
    if (lstat(RUNTIME "/lock", &expected) || fstat(6, &delegated) ||
        !S_ISREG(expected.st_mode) || expected.st_uid || expected.st_nlink != 1 ||
        expected.st_dev != delegated.st_dev || expected.st_ino != delegated.st_ino ||
        flock(6, LOCK_EX | LOCK_NB))
        return fail(UNAVAILABLE, "private_area_unavailable");
    int lifecycle = fcntl(6, F_DUPFD, 20);
    int data = data_directory();
    bool okay = lifecycle >= 0 && data >= 0 && private_traversal_identity() &&
        fstatat(state->directory, "system-update/request", &status, AT_SYMLINK_NOFOLLOW) < 0 && errno == ENOENT &&
        fstatat(state->directory, "system-update/held", &status, AT_SYMLINK_NOFOLLOW) < 0 && errno == ENOENT &&
        /* load() accepted a missing samba directory only on ENOENT. */
        (state->samba < 0 || (fstatat(state->samba, PRIVATE_SHARES_FILE, &status,
         AT_SYMLINK_NOFOLLOW) < 0 && errno == ENOENT)) &&
        (reconcile || private_md_missing(data)) && data_write_allowed();
    char fd[16], mode[12];
    snprintf(fd, sizeof(fd), "%d", lifecycle);
    int areas = okay && active_samba_mode(mode, fd) == 0 &&
        (!reconcile || private_md_reconcile(data)) ? private_md_open(data, !reconcile) : -1;
    bool valid = areas >= 0 && private_md_view_ok(data, areas, true);
    if (areas >= 0) close(areas);
    if (data >= 0) close(data);
    if (lifecycle >= 0) close(lifecycle);
    return valid ? OK : fail(UNAVAILABLE, "private_area_unavailable");
}
#endif

static json_t *group_candidates(void)
{
    json_t *groups = json_array();
    int lock = verified_publication();
    if (!groups || lock < 0) {
        if (lock >= 0)
            close(lock);
        return groups;
    }
    int output = memfd_create("revival-samba-groups", MFD_CLOEXEC);
    char *const args[] = {ACCOUNTS, "get", NULL};
    json_auto_t *report = output >= 0 && command(args, -1, output) == 0 &&
        lseek(output, 0, SEEK_SET) == 0 ? json_loadfd(output, JSON_REJECT_DUPLICATES, NULL) : NULL;
    if (output >= 0)
        close(output);
    close(lock);
    if (!json_is_true(json_object_get(report, "published"))) {
        json_decref(groups);
        return NULL;
    }
    size_t index;
    json_t *row;
    json_array_foreach(json_object_get(report, "groups"), index, row) {
        json_t *choice = json_pack("{s:O,s:O}", "name", json_object_get(row, "name"),
                                   "gid", json_object_get(row, "gid"));
        if (!choice || json_array_append_new(groups, choice) != 0) {
            json_decref(groups);
            return NULL;
        }
    }
    return groups;
}

static json_t *directory_candidates(void)
{
    json_auto_t *list = json_array();
    if (!list)
        return NULL;
    int data = data_directory();
    if (data < 0)
        return json_incref(list);
    DIR *directory = fdopendir(data);
    if (!directory) {
        close(data);
        return NULL;
    }
    struct dirent *entry;
    bool valid = true;
    while (json_array_size(list) < SHARE_DIRECTORY_CANDIDATES && (entry = readdir(directory)))
        if (safe_directory(data, entry->d_name) && json_array_append_new(list, json_string(entry->d_name)) != 0) {
            valid = false;
            break;
        }
    closedir(directory);
    return valid ? json_incref(list) : NULL;
}

static bool shares_revision(const struct state *state, const json_t *record, char revision[65])
{
    json_auto_t *combined = json_pack("[s,s,O]", state->share, state->legacy_directory, record);
    if (!combined || (state->private.count &&
        json_array_append_new(combined, private_record(&state->private)))) return false;
    char *text = json_dumps(combined, JSON_SORT_KEYS | JSON_COMPACT | JSON_ENSURE_ASCII);
    if (!text)
        return false;
    unsigned char digest[SHA256_DIGEST_LENGTH];
    bool valid = SHA256((unsigned char *)text, strlen(text), digest) != NULL;
    free(text);
    if (!valid)
        return false;
    for (size_t index = 0; index < sizeof(digest); index++)
        snprintf(revision + 2 * index, 3, "%02x", digest[index]);
    return true;
}



/* A failed write-policy check alone cannot distinguish a read-only mount
 * from an unavailable or unverified one. Inspect the managed mount itself. */
static const char *data_mount(void)
{
    int data = data_directory();
    if (data < 0)
        return passwd_mounts(DATA) == 0 ? "unmounted" : "unknown";
    struct statvfs status;
    int result = fstatvfs(data, &status);
    close(data);
    return result < 0 ? "unknown" : (status.f_flag & ST_RDONLY) ? "read-only" : "read-write";
}

static json_t *nfs_view(void)
{
    char *const args[] = {"/usr/sbin/revival-nfs-read-only", "inspect", NULL};
    int output = memfd_create("revival-nfs-view", MFD_CLOEXEC);
    if (output < 0)
        return json_null();
    char text[128];
    ssize_t size = command(args, -1, output) == 0 ? pread(output, text, sizeof(text), 0) : -1;
    close(output);
    json_auto_t *result = size > 0 && (size_t)size < sizeof(text) ?
        json_loadb(text, size, JSON_REJECT_DUPLICATES, NULL) : NULL;
    if (json_object_size(result) != 3 || !field(result, "active") ||
        !json_object_get(result, "read_client") || !json_object_get(result, "write_client"))
        return json_null();
    return json_incref(result);
}

static int shares_view(const struct state *state, const json_t *record, bool include_directories)
{
    char revision[65];
    json_auto_t *groups = group_candidates();
    if (!groups || !shares_revision(state, record, revision))
        return fail(UNAVAILABLE, "samba_shares_unavailable");
    json_t *primary = json_object_get(record, "primary_groups");
    const char *encryption = field(record, "primary_encryption");
    /* The CLI lists candidate directories. Only the web editor needs the
     * service snapshot, and a read-only mount needs no write-policy probe. */
    const char *mount = include_directories ? NULL : data_mount();
    bool check_write = mount ? !strcmp(mount, "read-write") : passwd_mounts(DATA) == 1;
    json_auto_t *result = json_pack("{s:s,s:{s:s,s:s,s:s},s:O,s:O,s:O,s:b}",
        "revision", revision, "legacy", "name", state->share, "directory", state->legacy_directory,
        "encryption", encryption ? encryption : "required",
        "shares", json_object_get(record, "shares"), "groups", groups,
        "primary_groups", primary ? primary : json_null(),
        "writable", check_write && data_write_allowed());
    if (!result || !private_report(result, state))
        return fail(UNAVAILABLE, "samba_shares_unavailable");
    if (include_directories) {
        json_auto_t *directories = directory_candidates();
        if (!directories || json_object_set(result, "directories", directories))
            return fail(UNAVAILABLE, "samba_shares_unavailable");
    } else {
        char mode[12];
        int active = active_samba_mode(mode, NULL);
        const char *samba = active < 0 ? "unknown" : active ? mode : "stopped";
        if (json_object_set_new(result, "mount", json_string(mount)) ||
            json_object_set_new(result, "samba", json_string(samba)) ||
            json_object_set_new(result, "access_revision", json_string(state->revision)) ||
            json_object_set_new(result, "nfs", nfs_view()))
            return fail(UNAVAILABLE, "samba_shares_unavailable");
    }
    return result && json_dumpf(result, stdout, JSON_COMPACT) == 0 && fputc('\n', stdout) != EOF ?
        OK : UNAVAILABLE;
}

static bool validate_share_config(const struct state *state, const struct share_policy *policy)
{
    char temporary[] = "/run/revival-samba-shares.XXXXXX";
    int output = mkostemp(temporary, O_CLOEXEC);
    if (output < 0)
        return false;
    FILE *input = fopen(SHARES_CONFIG, "re");
    FILE *stream = fdopen(output, "w");
    bool valid = input && stream;
    if (valid) {
        char line[1024];
        bool primary_seen = false;
        while (fgets(line, sizeof(line), input)) {
            if (!strcmp(line, "[data]\n")) {
                if (primary_seen || fprintf(stream, "[%s]\n", state->share) < 0) {
                    valid = false;
                    break;
                }
                primary_seen = true;
            } else if (fputs(line, stream) == EOF) {
                valid = false;
                break;
            }
        }
        if (valid && policy->primary.encryption_optional)
            valid = fputs("\n    server smb encrypt = if_required\n", stream) != EOF;
        valid = valid && !ferror(input) && primary_seen && emit_groups(stream, state, policy, true, false);
    }
    if (input)
        fclose(input);
    if (stream) {
        if (fclose(stream) != 0)
            valid = false;
    } else {
        close(output);
    }
    char *const args[] = {TESTPARM, "-s", temporary, "--option=state directory=/run",
        "--option=cache directory=/run", "--option=lock directory=/run", "--option=pid directory=/run", NULL};
    valid = valid && command(args, -1, -1) == 0;
    unlink(temporary);
    return valid;
}

static bool store_shares(const struct state *state, const json_t *record)
{
    if (!json_array_size(json_object_get(record, "shares")) && !json_object_get(record, "primary_groups") &&
        !json_object_get(record, "primary_encryption"))
        return (unlinkat(state->samba, SHARES_FILE, 0) == 0 || errno == ENOENT) &&
            fsync(state->samba) == 0;
    json_auto_t *compatible = json_deep_copy(record);
    if (!compatible)
        return false;
    uint32_t optional = json_object_get(compatible, "primary_encryption") ? 1u : 0u;
    json_object_del(compatible, "primary_encryption");
    size_t index;
    json_t *share;
    json_array_foreach(json_object_get(compatible, "shares"), index, share) {
        if (json_object_del(share, "encryption") == 0)
            optional |= 2u << index;
    }
    char temporary[] = STATE "/samba/.shares.XXXXXX";
    int fd = mkostemp(temporary, O_CLOEXEC);
    if (fd < 0)
        return false;
    optional = htole32(optional);
    bool valid = json_dumpfd(compatible, fd, JSON_COMPACT | JSON_SORT_KEYS | JSON_ENSURE_ASCII) == 0 &&
        (!optional || fsetxattr(fd, SHARES_ENCRYPTION, &optional, sizeof(optional), 0) == 0) &&
        fsync(fd) == 0;
    if (close(fd) != 0)
        valid = false;
    if (valid)
        valid = rename(temporary, STATE "/samba/" SHARES_FILE) == 0 && fsync(state->samba) == 0;
    if (!valid)
        unlink(temporary);
    return valid;
}

static int active_samba_mode(char mode[12], char *descriptor)
{
    char *const args[] = {SAMBA, descriptor ? "config-preflight" : "config-active", descriptor, NULL};
    int output = memfd_create("revival-samba-mode", MFD_CLOEXEC);
    if (output < 0)
        return -1;
    int result = command(args, -1, output);
    ssize_t length = pread(output, mode, 11, 0);
    close(output);
    if (result == 3)
        return 0;
    if (result != 0 || length < 1)
        return -1;
    mode[length] = '\0';
    if (strcmp(mode, "read-only\n") && strcmp(mode, "read-write\n"))
        return -1;
    mode[length - 1] = '\0';
    return 1;
}

static bool start_samba_mode(const char *mode, char *descriptor)
{
    char *const args[] = {!strcmp(mode, "read-write") ? "/usr/sbin/revival-smb-read-write" : SAMBA,
        "start", descriptor, NULL};
    return command(args, -1, -1) == 0;
}

static int shares_set(struct state *state, const json_t *before, const struct share_policy *previous,
                      bool include_directories)
{
    struct stat update;
    if (fstatat(state->directory, "system-update/request", &update, AT_SYMLINK_NOFOLLOW) == 0 || errno != ENOENT ||
        fstatat(state->directory, "system-update/held", &update, AT_SYMLINK_NOFOLLOW) == 0 || errno != ENOENT)
        return fail(CONFLICT, "system_update_in_progress");
    char input[SHARES_LIMIT + 2];
    size_t size = fread(input, 1, sizeof(input), stdin);
    json_auto_t *request = size <= SHARES_LIMIT && !ferror(stdin) ?
        json_loadb(input, size, JSON_REJECT_DUPLICATES, NULL) : NULL;
    json_t *area = json_object_get(request, "private_area");
    const char *revision = field(request, "revision");
    json_t *primary = json_object_get(request, "primary_groups");
    json_t *primary_encryption = json_object_get(request, "primary_encryption");
    char expected[65];
    if (!json_is_object(request) || (area ? json_object_size(request) != 2 :
        json_object_size(request) != 2u + !!primary + !!primary_encryption) || !revision ||
        strlen(revision) != 64 || strspn(revision, "0123456789abcdef") != 64 ||
        (!area && !json_is_array(json_object_get(request, "shares"))) ||
        (primary && !json_is_null(primary) && !json_is_array(primary)))
        return fail(INVALID, "invalid_shares_request");
    if (!shares_revision(state, before, expected))
        return fail(UNAVAILABLE, "samba_shares_unavailable");
    if (strcmp(revision, expected))
        return fail(CONFLICT, "samba_shares_revision_conflict");
    /* Cancellation only forgets an unpublished intent. Never remove an
     * inode, infer absence on an offline disk, or require the group to still
     * exist. No reload is needed as pending entries never enter smb.conf. */
    const char *operation = field(area, "mode");
    if (operation && !strcmp(operation, "cancel")) {
        const char *group = field(area, "group");
        json_int_t gid = json_integer_value(json_object_get(area, "gid"));
        if (!group || json_object_size(area) != 3 || !account_name(group) ||
            gid <= MANAGED_FIRST_GID || gid > MANAGED_LAST_GID)
            return fail(INVALID, "private_area_invalid");
        if (state->private_invalid) return fail(UNAVAILABLE, "private_area_unavailable");
        struct private_catalog *catalog = &state->private;
        size_t i = 0;
        while (i < catalog->count && catalog->areas[i].entry.groups[0].gid != gid) ++i;
        if (i == catalog->count || !catalog->areas[i].pending ||
            strcmp(catalog->areas[i].entry.groups[0].name, group))
            return fail(CONFLICT, "private_area_conflict");
        int lifecycle = samba_lifecycle_lock(RUNTIME);
        if (lifecycle < 0) return fail(UNAVAILABLE, "samba_lifecycle_busy");
        bool absent = private_area_absent((gid_t)gid, catalog->areas[i].token);
#ifdef PRIVATE_RAID
        absent = absent && data_write_allowed();
#endif
        if (!absent) {
            close(lifecycle);
            return fail(CONFLICT, "private_area_pending");
        }
        --catalog->count;
        if (i < catalog->count)
            memmove(&catalog->areas[i], &catalog->areas[i+1], (catalog->count-i)*sizeof(catalog->areas[0]));
        bool stored = store_private(state);
        close(lifecycle);
        if (!stored) return fail(UNAVAILABLE, "private_area_unavailable");
        return shares_view(state, before, include_directories);
    }
    if (!primary)
        primary = json_object_get(before, "primary_groups");
    if (!primary_encryption)
        primary_encryption = json_object_get(before, "primary_encryption");
    bool group_primary = json_is_array(primary);
    json_auto_t *after = json_pack("{s:i,s:O}", "version", group_primary ? 2 : 1,
                                  "shares", json_object_get(area ? before : request, "shares"));
    struct share_policy policy;
    if (!after || (group_primary && json_object_set(after, "primary_groups", primary)) ||
        (primary_encryption && json_object_set(after, "primary_encryption", primary_encryption)))
        return fail(UNAVAILABLE, "samba_shares_unavailable");
    if (!share_policy_parse(after, state->share, &policy))
        return fail(INVALID, "invalid_share_policy");
    if (!policy.primary.encryption_optional)
        json_object_del(after, "primary_encryption");
    for (size_t index = 0; index < policy.count; index++) {
        struct share_entry *share = &policy.shares[index];
        json_t *row = json_array_get(json_object_get(after, "shares"), index);
        const struct share_entry *old = share_policy_find(previous, share->name);
        if (!json_object_get(row, "encryption") && old && old->encryption_optional &&
            !strcmp(share->directory, old->directory)) {
            if (json_object_set_new(row, "encryption", json_string("if_required")))
                return fail(UNAVAILABLE, "samba_shares_unavailable");
            share->encryption_optional = true;
        }
        if (!share->encryption_optional)
            json_object_del(row, "encryption");
    }
    struct state next = *state;
    struct private_area *create = NULL;
    if (area) {
        if (state->private_invalid) return fail(UNAVAILABLE, "private_area_unavailable");
        int result = private_plan(&next, area, &policy, &create);
        if (result != OK) return result;
    }
    if (private_conflicts(&next.private, &policy, state->share))
        return fail(CONFLICT, "private_area_conflict");
    if (!area && (policy.count || policy.primary_by_group)) {
        int lock = verified_publication();
        if (lock < 0)
            return fail(UNAVAILABLE, "native_publication_unavailable");
        bool current = share_policy_groups_current(&policy, previous);
        close(lock);
        if (!current)
            return fail(CONFLICT, "samba_share_groups_changed");
        if (!policy_directories_exist(state, &policy, previous, false))
            return fail(CONFLICT, "samba_share_directories_unavailable");
    }
    if (!area && json_equal(before, after))
        return shares_view(state, before, include_directories);
    if (!create && !validate_share_config(&next, &policy))
        return fail(UNAVAILABLE, "samba_share_config_invalid");
    if (state->samba < 0)
        return fail(UNAVAILABLE, "samba_state_required");
    int lifecycle = samba_lifecycle_lock(RUNTIME);
    if (lifecycle < 0)
        return fail(UNAVAILABLE, "samba_lifecycle_busy");
    char mode[12], descriptor[16];
    snprintf(descriptor, sizeof(descriptor), "%d", lifecycle);
    int active = active_samba_mode(mode, descriptor);
    char *const stop[] = {SAMBA, "stop", descriptor, NULL};
    if (active < 0) {
        close(lifecycle);
        return fail(UNAVAILABLE, "samba_restart_unavailable");
    }
#ifdef PRIVATE_RAID
    if (create && !data_write_allowed()) {
        close(lifecycle);
        return fail(UNAVAILABLE, "private_area_unavailable");
    }
#endif
    /* Persist an unpublished intent before touching MD. A failed operation
     * can resume only for this exact group, GID and seal. Rollback restores
     * the intent, never a grant or an untracked accessible directory. */
    if (create && !create->token[0]) {
        unsigned char nonce[16];
        if (getrandom(nonce, sizeof(nonce), GRND_NONBLOCK) != (ssize_t)sizeof(nonce)) {
            close(lifecycle);
            return fail(UNAVAILABLE, "private_area_unavailable");
        }
        for (size_t i = 0; i < sizeof(nonce); ++i)
            snprintf(create->token + 2*i, 3, "%02x", (unsigned)nonce[i]);
        struct private_area *pending = &state->private.areas[state->private.count++];
        *pending = *create;
        pending->entry.groups[0].permission = SHARE_NONE;
        pending->pending = true;
        if (!store_private(state)) {
            close(lifecycle);
            return fail(UNAVAILABLE, "private_area_unavailable");
        }
    }
    if (create && (!private_area_create(create->entry.groups[0].gid, create->token) ||
                   !private_area_valid(create->entry.groups[0].gid, create->token) ||
                   !validate_share_config(&next, &policy))) {
        close(lifecycle);
        return fail(UNAVAILABLE, "private_area_pending");
    }
    if (active && command(stop, -1, -1) != 0) {
        close(lifecycle);
        return fail(UNAVAILABLE, "samba_stop_unconfirmed");
    }
    if ((area ? store_private(&next) : store_shares(&next, after)) && (!active || start_samba_mode(mode, descriptor))) {
        close(lifecycle);
        return shares_view(&next, after, include_directories);
    }
    bool stopped = !active || command(stop, -1, -1) == 0;
    bool restored = (area ? store_private(state) : store_shares(state, before)) && stopped && (!active || start_samba_mode(mode, descriptor));
    close(lifecycle);
    if (!restored)
        return fail(UNAVAILABLE, "samba_share_rollback_unconfirmed");
    return fail(UNAVAILABLE, "samba_share_change_reverted");
}

static bool add_file_root(json_t *roots, const char *name, const char *directory,
                          enum share_permission permission)
{
    if (permission == SHARE_NONE)
        return true;
    json_t *row = json_pack("{s:s,s:s,s:s}", "name", name, "directory", directory,
                            "permission", permission == SHARE_WRITE ? "write" : "read");
    return row && json_array_append_new(roots, row) == 0;
}

static int file_roots(struct state *state, const char *actor, const char *uid, const char *admin)
{
    if (!account_name(actor) || !*uid || strspn(uid, "0123456789") != strlen(uid) ||
        strlen(uid) != 4 || (strcmp(admin, "0") && strcmp(admin, "1")))
        return fail(INVALID, "invalid_file_subject");
    uid_t number = (uid_t)strtoul(uid, NULL, 10);
    int lock = verified_publication();
    if (lock < 0)
        return fail(UNAVAILABLE, "native_publication_unavailable");
    bool valid = native_identity(actor, number) && native_unlocked(actor);
    bool administrator = !strcmp(admin, "1");
    if (administrator) {
        struct share_entry roles = {.group_count = 1, .groups = {{.name = "revival-admin", .gid = 3100,
            .permission = SHARE_READ}}};
        valid = valid && share_policy_permission(&roles, actor) == SHARE_READ;
    }
    struct share_policy policy;
    json_auto_t *record = valid ? read_shares(state) : NULL;
    json_auto_t *roots = json_array();
    if (valid && roots && share_policy_parse(record, state->share, &policy)) {
        json_t *identity = find_user(json_object_get(state->record, "native"), actor, NULL);
        bool linked = identity && granted(identity, true) &&
            json_integer_value(json_object_get(identity, "uid")) == (json_int_t)number;
        enum share_permission legacy = SHARE_NONE;
        if (administrator)
            legacy = SHARE_WRITE;
        else if (linked && policy.primary_by_group)
            legacy = share_policy_permission(&policy.primary, actor);
        else if (linked && access_mode(field(identity, "permission")))
            legacy = !strcmp(field(identity, "permission"), "write") ? SHARE_WRITE : SHARE_READ;
        valid = add_file_root(roots, state->share, state->legacy_directory, legacy);
        if (valid && administrator && strcmp(state->legacy_directory, "."))
            valid = add_file_root(roots, "@volume", ".", SHARE_WRITE);
        for (size_t index = 0; valid && index < policy.count; index++) {
            const struct share_entry *share = &policy.shares[index];
            enum share_permission permission = administrator ? SHARE_WRITE : linked ?
                share_policy_permission(share, actor) : SHARE_NONE;
            valid = add_file_root(roots, share->name, share->directory, permission);
        }
    } else {
        valid = false;
    }
    close(lock);
    if (!valid)
        return fail(UNAVAILABLE, "file_roots_unavailable");
    json_auto_t *result = json_pack("{s:O}", "roots", roots);
    return result && json_dumpf(result, stdout, JSON_COMPACT) == 0 && fputc('\n', stdout) != EOF ?
        OK : UNAVAILABLE;
}

/* Report the primary policy only. The availability check for native
 * credentials also applies in individual mode, without changing its ACL.
 * Neither service readiness nor filesystem access is implied. */
static const char *primary_permission(json_t *user, bool native, const struct share_policy *policy,
                                      bool available, bool writable)
{
    if (native && (!available || !native_unlocked(field(user, "name"))))
        return "unavailable";
    if (!native && policy->primary_by_group)
        return "none";
    enum share_permission permission = smb_permission(user, policy->primary_by_group ? &policy->primary : NULL);
    if (permission == SHARE_NONE)
        return "none";
    return writable && permission == SHARE_WRITE ? "write" : "read";
}

static json_t *access_report(struct state *state, const struct share_policy *policy,
                             json_t *candidates, bool published, bool writable)
{
    json_auto_t *visible = json_array();
    if (!visible)
        return NULL;
    json_t *lists[] = {json_object_get(state->record, "users"), json_object_get(state->record, "native")};
    bool shared = false;
    for (size_t list = 0; list < 2; list++) {
        size_t index;
        json_t *user;
        json_array_foreach(lists[list], index, user) {
            if (inactive(user))
                continue;
            const char *name = field(user, "name");
            bool effective = granted(user, list != 0);
            const char *primary = primary_permission(user, list != 0, policy, published && effective, writable);
            json_auto_t *item = json_pack("{s:s,s:s,s:s}", "name", name, "permission", field(user, "permission"),
                                          "primary_permission", primary);
            if (!item || !identity_json(item, name, (uid_t)json_integer_value(json_object_get(user, "uid")), list == 0))
                return NULL;
            if (list != 0 && (json_object_set_new(item, "linked", json_true()) != 0 ||
                json_object_set_new(item, "syncing", json_boolean(!effective)) != 0))
                return NULL;
            if (json_array_append(visible, item) != 0)
                return NULL;
            shared |= effective && access_mode(field(user, "permission"));
        }
    }
    shared |= policy->primary_by_group;
    json_t *output = json_pack("{s:s,s:s,s:O,s:O,s:b,s:b,s:b,s:s}", "revision", state->revision,
        "share", state->share, "users", visible, "linux_candidates", candidates, "writable", writable,
        "setup_available", writable && state->samba < 0,
        "primary_by_group", policy->primary_by_group, "file_identity", shared ? "shared" : "native");
    if (output && shared && json_object_set_new(output, "filesystem_user", json_string("revival")) != 0) {
        json_decref(output);
        return NULL;
    }
    return output;
}

static int view(struct state *state)
{
    json_auto_t *shares = read_shares(state);
    struct share_policy policy;
    if (!shares || !share_policy_parse(shares, state->share, &policy))
        return UNAVAILABLE;
    bool writable = passwd_mounts(DATA) == 1 && data_write_allowed();
    /* Keep the publication verified by accounts get stable through the NSS
     * lookups. Its own shared lock expires when the child returns. */
    int lock = json_array_size(json_object_get(state->record, "native")) ? shared_publication_lock() : -1;
    bool published;
    json_auto_t *candidates = linux_candidates(state, &published);
    json_auto_t *output = candidates ?
        access_report(state, &policy, candidates, lock >= 0 && published, writable) : NULL;
    if (lock >= 0)
        close(lock);
    if (!output || json_dumpf(output, stdout, JSON_COMPACT) != 0 || fputc('\n', stdout) == EOF)
        return UNAVAILABLE;
    return OK;
}

static json_t *read_body(char *data)
{
    size_t size = fread(data, 1, MAX_REQUEST + 1, stdin);
    if (size > MAX_REQUEST || ferror(stdin))
        return NULL;
    data[size] = '\0';
    return json_loadb(data, size, JSON_REJECT_DUPLICATES, NULL);
}

static int setup_samba(struct state *state, const json_t *body)
{
    const char *revision=field(body,"revision");
    if (json_object_size(body)!=1 || !revision || strlen(revision)!=64 ||
        strspn(revision,"0123456789abcdef")!=64)
        return fail(INVALID,"invalid_request");
    struct stat status;
    if (strcmp(revision,state->revision) || state->samba>=0 ||
        fstatat(state->directory,"system-update/request",&status,AT_SYMLINK_NOFOLLOW)==0 || errno!=ENOENT ||
        fstatat(state->directory,"system-update/held",&status,AT_SYMLINK_NOFOLLOW)==0 || errno!=ENOENT)
        return fail(CONFLICT,"samba_initial_setup_conflict");
    int lifecycle=samba_lifecycle_lock(RUNTIME);
    if (lifecycle<0)
        return fail(UNAVAILABLE,"samba_lifecycle_busy");
    char descriptor[16],mode[12];
    snprintf(descriptor,sizeof(descriptor),"%d",lifecycle);
    if (!data_write_allowed() || active_samba_mode(mode,descriptor)!=0) {
        close(lifecycle);
        return fail(UNAVAILABLE,"samba_initial_setup_unavailable");
    }

    char stage[]=STATE "/.samba-initial.XXXXXX";
    if (!mkdtemp(stage)) {
        close(lifecycle);
        return fail(UNAVAILABLE,"samba_initial_setup_unavailable");
    }
    char private[sizeof(stage)+sizeof("/private")],cache[sizeof(stage)+sizeof("/state")];
    char config[sizeof(stage)+sizeof("/smb.conf")],database[sizeof(private)+sizeof("/passdb.tdb")];
    snprintf(private,sizeof(private),"%s/private",stage);
    snprintf(cache,sizeof(cache),"%s/state",stage);
    snprintf(config,sizeof(config),"%s/smb.conf",stage);
    snprintf(database,sizeof(database),"%s/passdb.tdb",private);
    int directory=guard_dir(stage);
    int fd=directory>=0 && mkdir(private,0700)==0 && mkdir(cache,0700)==0 ?
        open(config,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600) : -1;
    bool okay=fd>=0 && dprintf(fd,"[global]\nserver role = standalone server\nprivate dir = %s\n"
        "state directory = %s\nlock directory = %s\ncache directory = %s\npassdb backend = tdbsam:%s\n",
        private,cache,cache,cache,database)>0;
    if (fd>=0 && close(fd)<0)
        okay=false;
    /* A native TDB listing initializes an empty database. No user is granted
     * access until the administrator completes an ordinary account action. */
    int listing=okay ? memfd_create("samba-empty-passdb",MFD_CLOEXEC) : -1;
    char *const list[]={PDBEDIT,"-s",config,"-L",NULL};
    okay=listing>=0 && command(list,-1,listing)==0 && fstat(listing,&status)==0 &&
        status.st_size==0 && unlink(config)==0;
    if (listing>=0)
        close(listing);
    fd=okay ? open(database,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC) : -1;
    okay=fd>=0 && file_is(fd,S_IFREG,0600,16*1024*1024) && fstat(fd,&status)==0 && status.st_size>0;
    if (fd>=0)
        close(fd);
    /* The service manager retains the separate normal start action and its guards. */
    fd=okay ? openat(directory,"write-enabled",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600) : -1;
    okay=fd>=0 && syncfs(directory)==0 && data_write_allowed() &&
        renameat2(AT_FDCWD,stage,state->directory,"samba",RENAME_NOREPLACE)==0;
    if (fd>=0)
        close(fd);
    if (directory>=0)
        close(directory);
    if (!okay) {
        char *const remove[]={"/bin/busybox","rm","-r","--",stage,NULL};
        command(remove,-1,-1);
    } else {
        okay=fsync(state->directory)==0;
        state->samba=openat(state->directory,"samba",O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        okay=okay && state->samba>=0;
    }
    close(lifecycle);
    return okay ? view(state) : fail(UNAVAILABLE,"samba_initial_setup_unavailable");
}

static bool known_action(const char *action)
{
    return !strcmp(action, "create") || !strcmp(action, "permission") ||
        !strcmp(action, "password") || !strcmp(action, "revoke");
}

static bool shared_state_descriptor(const struct state *state, const char *descriptor)
{
    if (!descriptor || !*descriptor || strspn(descriptor, "0123456789") != strlen(descriptor))
        return false;
    errno = 0;
    long id = strtol(descriptor, NULL, 10);
    struct stat expected, actual;
    if (errno || id < 3 || id > INT_MAX || fstat(state->directory, &expected) != 0 ||
        fstat((int)id, &actual) != 0 || expected.st_dev != actual.st_dev || expected.st_ino != actual.st_ino)
        return false;
    /* A trusted caller owns and retains the shared lock. Refuse an unlocked
     * descriptor when no lock covers the verified directory. */
    if (flock(state->directory, LOCK_EX | LOCK_NB) == 0) {
        flock(state->directory, LOCK_UN);
        return false;
    }
    return errno == EWOULDBLOCK;
}

int main(int argc, char **argv)
{
    if (geteuid() != 0)
        return fail(UNAVAILABLE, "requires_root");
    const struct rlimit no_core = {0, 0};
    if (setrlimit(RLIMIT_CORE, &no_core) != 0)
        return fail(UNAVAILABLE, "core_limit");
    umask(077);
    bool prepare = false;
#ifdef PRIVATE_RAID
    prepare = argc == 3 && (!strcmp(argv[1], "--prepare-private") || !strcmp(argv[1], "--reconcile-private")) && !strcmp(argv[2], "6");
#endif
    bool render = (argc == 3 || argc == 4) && !strcmp(argv[1], "--render") &&
        (argc == 3 || !strcmp(argv[3], "yes") || !strcmp(argv[3], "no"));
    bool shares_get = argc == 2 && (!strcmp(argv[1], "shares-get") || !strcmp(argv[1], "shares-view"));
    bool shares_change = argc == 2 && (!strcmp(argv[1], "shares-set") || !strcmp(argv[1], "shares-apply"));
    bool check_legacy_paths = argc == 4 && !strcmp(argv[3], "check-legacy-paths");
    bool state_format = (argc == 3 || check_legacy_paths) && !strcmp(argv[1], "--state-format-locked");
    bool shares_validate = argc == 4 && !strcmp(argv[1], "--shares-validate");
    bool roots = argc == 5 && !strcmp(argv[1], "--file-roots");
    bool roots_locked = argc == 6 && !strcmp(argv[1], "--file-roots-locked");
    bool linked_lookup = argc == 3 && (!strcmp(argv[1], "--is-linked") || !strcmp(argv[1], "--pending-link")) && account_name(argv[2]);
    bool sync = argc == 4 && !strcmp(argv[1], "--synchronize-native");
    bool project = argc == 3 && !strcmp(argv[1], "--native-project");
    bool bootstrap = argc == 3 && !strcmp(argv[1], "--bootstrap-reserved") && account_name(argv[2]);
    bool migration = argc == 3 && !strcmp(argv[1], "--migration-reserved") && account_name(argv[2]);
    bool reserved = bootstrap || migration ||
        (argc == 3 && !strcmp(argv[1], "--legacy-reserved") && account_name(argv[2]));
    bool internal = argc == 4 && !strcmp(argv[1], "--apply") && known_action(argv[2]);
    const char *action = internal ? argv[2] : argc == 2 ? argv[1] : "";
    bool setup = !strcmp(action,"setup");
    if (!prepare && !project && !reserved && !render && !internal && !linked_lookup && !sync && !shares_get && !state_format &&
        !shares_change && !shares_validate && !roots && !roots_locked &&
        strcmp(action, "get") && !setup && !known_action(action))
        return fail(INVALID, "invalid_action");

    if ((prepare || project || render || internal || sync || shares_get || shares_change || shares_validate || state_format ||
         roots || roots_locked || setup || known_action(action)) && !initial_mount_namespace())
        return fail(UNAVAILABLE, "initial_mount_namespace_required");
    struct state state = {0};
    int lock = shares_get || roots ? LOCK_SH :
        !project && !reserved && !render && !internal && !linked_lookup && !sync &&
        !shares_validate && !roots_locked && !state_format ? LOCK_EX : 0;
    if (!load(&state, lock))
        return fail(UNAVAILABLE, "verified_state_required");
#ifdef PRIVATE_RAID
    if (prepare) return prepare_private(&state, !strcmp(argv[1], "--reconcile-private"));
#endif
    if (roots)
        return file_roots(&state, argv[2], argv[3], argv[4]);
    if (roots_locked)
        return shared_state_descriptor(&state, argv[2]) ?
            file_roots(&state, argv[3], argv[4], argv[5]) : fail(UNAVAILABLE, "verified_state_lock_required");
    if (shares_get || shares_change || shares_validate || state_format || render) {
        json_auto_t *record = read_shares(&state);
        struct share_policy policy;
        if (shares_validate)
            return share_policy_parse(record, argv[2], &policy) && private_names_ok(&state.private, &policy, argv[2]) &&
                (!strcmp(argv[3], ".") || share_policy_directory_name(argv[3])) ?
                OK : fail(CONFLICT, "samba_share_policy_invalid");
        if (!share_policy_parse(record, state.share, &policy))
            return fail(UNAVAILABLE, "samba_share_policy_unavailable");
        /* A rollback may have introduced a legacy name. Leave ordinary
         * shares accessible and suppress only the conflicting private one. */
        private_conflicts(&state.private, &policy, state.share);
        if (state_format) {
            if (!shared_state_descriptor(&state, argv[2]))
                return fail(UNAVAILABLE, "verified_state_lock_required");
            unsigned required = share_policy_state_format(&policy);
            if (required == 1 && check_legacy_paths && !policy_directories_exist(&state, &policy, NULL, true))
                return puts("legacy_paths_unavailable") == EOF ? UNAVAILABLE : OK;
            return printf("%u\n", required) < 0 ? UNAVAILABLE : OK;
        }
        if (shares_get)
            return shares_view(&state, record, !strcmp(argv[1], "shares-get"));
        if (shares_change)
            return shares_set(&state, record, &policy, !strcmp(argv[1], "shares-set"));
        if (!state.private.count && !policy.count && !policy.primary_by_group && !policy.primary.encryption_optional &&
            json_array_size(json_object_get(state.record, "users")) == 0 &&
            json_array_size(json_object_get(state.record, "native")) == 0)
            return OK;
        if (!policy_directories_exist(&state, &policy, NULL, false))
            return fail(UNAVAILABLE, "samba_share_directories_unavailable");
        const bool writable = argc == 4 && !strcmp(argv[3], "no");
        return install_passwd(json_object_get(state.record, "users")) &&
            write_config(&state, argv[2], writable, &policy) ? OK : fail(UNAVAILABLE, "account_overlay_unavailable");
    }
    json_t *users = json_object_get(state.record, "users");
    if (linked_lookup) {
        json_t *link = find_user(json_object_get(state.record, "native"), argv[2], NULL);
        return link && (!strcmp(argv[1], "--is-linked") || syncing(link)) ? 0 : 1;
    }
    if (reserved) {
        if (find_user(json_object_get(state.record, "native"), argv[2], NULL)) return 0;
        size_t index;
        json_t *user;
        json_array_foreach(users, index, user)
            if (!strcmp(argv[2], field(user, "name"))) return 0;
        if (migration) return migration_name(&state, argv[2]);
        if (bootstrap && state.samba >= 0) {
            /* Factory onboarding is separate from a Samba passdb upgrade. */
            int private = openat(state.samba, "private", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            if (private < 0) return errno == ENOENT ? 1 : UNAVAILABLE;
            struct stat db;
            int clear = file_is(private, S_IFDIR, 0700, 0) &&
                fstatat(private, "passdb.tdb", &db, AT_SYMLINK_NOFOLLOW) != 0 && errno == ENOENT;
            close(private);
            if (!clear) return UNAVAILABLE;
        }
        return 1;
    }
    if (project) {
        if (json_array_size(users) == 0 && access(STATE "/accounts", F_OK) != 0)
            return errno == ENOENT ? OK : UNAVAILABLE;
        int dir = publication_dir(false);
        bool okay = dir >= 0 && projection_delegate(dir, argv[2]) >= 0 &&
            invalidate_publication(dir) && (mkdir(RUNTIME, 0700) == 0 || errno == EEXIST) &&
            compose_passwd(users);
        if (dir >= 0) close(dir);
        return okay ? OK : UNAVAILABLE;
    }
    if (!strcmp(action, "get"))
        return view(&state);

    char data[MAX_REQUEST + 2] = {0};
    json_auto_t *body = read_body(data);
    if (setup) {
        int result=setup_samba(&state,body);
        explicit_bzero(data,sizeof(data));
        return result;
    }
    json_t *existing;
    bool linked;
    int result = sync ? sync_native(&state, body, argv[2], argv[3]) :
        request_op(&state, action, body, &existing, &linked);
    if (result == OK && internal) {
        result = apply(&state, action, body, argv[3]);
    } else if (result == OK && !sync) {
        int fd = memfd_create("samba-access-request", MFD_CLOEXEC);
        size_t length = strlen(data);
        char *const args[] = {SAMBA, "access-transaction", (char *)action, NULL};
        result = fd >= 0 && write(fd, data, length) == (ssize_t)length && lseek(fd, 0, SEEK_SET) == 0 ?
            command(args, fd, -1) : UNAVAILABLE;
        if (fd >= 0)
            close(fd);
    }
    explicit_bzero(data, sizeof(data));
    if (result == SAMBA_RESTART_UNAVAILABLE)
        return fail(UNAVAILABLE, "samba_restart_unavailable");
    if (result != OK)
        return result == INVALID ? fail(INVALID, "invalid_request") :
               result == CONFLICT ? fail(CONFLICT, "revision_or_account_conflict") :
               fail(UNAVAILABLE, "samba_change_unconfirmed");
    if (internal || sync)
        return OK;
    if (!load(&state, false))
        return fail(UNAVAILABLE, "reload_required");
    return view(&state);
}
