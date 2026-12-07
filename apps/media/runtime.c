#define _GNU_SOURCE
#include <fcntl.h>
#include <grp.h>
#include <jansson.h>
#include <sqlite3.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>

#define SERVICE_ID 455
#define RUN "/run/revival-media"
#define ENGINE_TMP RUN "/jail/tmp"
#define CATALOG "/var/lib/revival-state/apps/data/media/catalog"
#define CATALOG_PAGE_SIZE 24

static ssize_t read_file(const char *path, uid_t uid, char *bytes, size_t limit, bool tail)
{
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return -1;
    struct stat info;
    ssize_t count = -1;
    if (!fstat(fd, &info) && S_ISREG(info.st_mode) && info.st_uid == uid && info.st_nlink == 1) {
        off_t offset = tail && info.st_size > (off_t)limit ? info.st_size - (off_t)limit : 0;
        if (tail || info.st_size <= (off_t)limit)
            count = pread(fd, bytes, limit, offset);
        if (count >= 0)
            bytes[count] = 0;
    }
    close(fd);
    return count;
}

static bool media_count(const char *value)
{
    return !strcmp(value, "-") || (value[0] && strlen(value) < 11 &&
           strspn(value, "0123456789") == strlen(value) &&
           (value[0] != '0' || !value[1]));
}

static json_t *video_name(const char *path)
{
    char name[129];
    const char *base = strrchr(path, '/') + 1;
    size_t size = strnlen(base, sizeof(name) - 1);
    for (size_t i = 0; i < size; i++) {
        unsigned char byte = (unsigned char)base[i];
        name[i] = byte < 32 || byte == 127 ? ' ' : base[i];
    }
    for (unsigned attempt = 0; attempt < 4 && size; attempt++, size--) {
        json_t *value = json_stringn(name, size);
        if (value) return value;
    }
    return json_string("Video");
}

static int catalog(const char *address, const char *port, const char *after)
{
    if (!*after || strlen(after) > 15 || after[strspn(after, "0123456789")])
        return 2;

    int directory = open(CATALOG, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (directory < 0)
        return 4;
    struct stat info;
    bool ready = !fstat(directory, &info) && info.st_uid == SERVICE_ID &&
                 info.st_gid == SERVICE_ID && (info.st_mode & 0777) == 0700 &&
                 !fchdir(directory) && !chroot(".") && !chdir("/");
    close(directory);
    if (!ready || setgroups(0, NULL) || setresgid(SERVICE_ID, SERVICE_ID, SERVICE_ID) ||
        setresuid(SERVICE_ID, SERVICE_ID, SERVICE_ID) || prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
        return 4;

    static const char query[] =
        "SELECT ID, PATH, MIME FROM DETAILS WHERE ID > ?1 AND ID <= 999999999999999 "
        "AND PATH GLOB '/media/*' AND MIME GLOB 'video/*' ORDER BY ID LIMIT ?2";
    sqlite3 *database = NULL;
    sqlite3_stmt *rows = NULL;
    json_t *items = json_array();
    int result = 4;
    if (!items || sqlite3_open_v2("files.db", &database, SQLITE_OPEN_READONLY | SQLITE_OPEN_NOFOLLOW, NULL) ||
        sqlite3_db_config(database, SQLITE_DBCONFIG_TRUSTED_SCHEMA, 0, NULL) ||
        sqlite3_busy_timeout(database, 500) || sqlite3_prepare_v2(database, query, -1, &rows, NULL) ||
        sqlite3_bind_int64(rows, 1, strtoll(after, NULL, 10)) ||
        sqlite3_bind_int(rows, 2, CATALOG_PAGE_SIZE + 1))
        goto done;

    sqlite3_int64 last = 0;
    int step;
    while ((step = sqlite3_step(rows)) == SQLITE_ROW && json_array_size(items) < CATALOG_PAGE_SIZE) {
        last = sqlite3_column_int64(rows, 0);
        const char *path = (const char *)sqlite3_column_text(rows, 1);
        const char *mime = (const char *)sqlite3_column_text(rows, 2);
        if (!path || !mime) goto done;
        json_t *name = video_name(path);
        if (!name || json_array_append_new(items, json_pack("{s:I,s:o,s:s}", "id", (json_int_t)last,
                                                           "name", name, "mime", mime)))
            goto done;
    }
    if (step == SQLITE_DONE || step == SQLITE_ROW) {
        json_t *response = json_pack("{s:s,s:i,s:O,s:o}", "address", address, "port", atoi(port),
                                     "items", items, "next", step == SQLITE_ROW ?
                                     json_integer((json_int_t)last) : json_null());
        if (response && !json_dumpf(response, stdout, JSON_COMPACT) && putchar('\n') != EOF)
            result = 0;
        json_decref(response);
    }

done:
    sqlite3_finalize(rows);
    sqlite3_close(database);
    json_decref(items);
    return result;
}

int main(int argc, char **argv)
{
    if (argc == 5 && !strcmp(argv[1], "catalog"))
        return catalog(argv[2], argv[3], argv[4]);
    if (argc == 3 && !strcmp(argv[1], "filesystem")) {
        struct statfs info;
        if (statfs(argv[2], &info))
            return 4;
        printf("%lx:%08x%08x\n", (unsigned long)info.f_type,
               (unsigned)info.f_fsid.__val[0], (unsigned)info.f_fsid.__val[1]);
        return 0;
    }
    if (argc == 3 && !strcmp(argv[1], "identity")) {
        json_t *info = json_loadf(stdin, JSON_REJECT_DUPLICATES, NULL);
        json_t *volume = json_array_get(json_object_get(info, "volumes"), 0);
        const char *path = json_string_value(json_object_get(volume, "mountpoint"));
        const char *device = json_string_value(json_object_get(volume, "device"));
        json_int_t mount = json_integer_value(json_object_get(volume, "mount_id"));
        bool valid = path && !strcmp(path, argv[2]) && device && mount > 0 &&
                     strspn(device, "0123456789:") == strlen(device) && strchr(device, ':');
        if (valid)
            printf("%" JSON_INTEGER_FORMAT " %s\n", mount, device);
        json_decref(info);
        return valid ? 0 : 4;
    }
    if (argc != 2)
        return 2;
    if (!strcmp(argv[1], "hz")) {
        printf("%ld\n", sysconf(_SC_CLK_TCK));
        return 0;
    }
    if (!strcmp(argv[1], "scan")) {
        char bytes[129], phase[9], audio[11], video[11], photo[11], extra;
        unsigned long revision;
        if (read_file(ENGINE_TMP "/minidlna.pid.scan", SERVICE_ID, bytes, sizeof(bytes) - 1, false) <= 0 ||
            sscanf(bytes, "%lu %8s %10s %10s %10s %c", &revision, phase, audio, video, photo, &extra) != 5 ||
            (strcmp(phase, "idle") && strcmp(phase, "scanning") && strcmp(phase, "failed")) ||
            !media_count(audio) || !media_count(video) || !media_count(photo))
            return 3;
        printf("%lu %s %s %s %s\n", revision, phase, audio, video, photo);
        return 0;
    }
    if (!strcmp(argv[1], "log")) {
        char bytes[1025];
        ssize_t count = read_file(ENGINE_TMP "/minidlna.log", SERVICE_ID, bytes, sizeof(bytes) - 1, true);
        if (count <= 0) {
            count = read_file(RUN "/start.log", 0, bytes, sizeof(bytes) - 1, true);
            if (count < 0)
                count = 0;
            size_t remaining = sizeof(bytes) - 1 - (size_t)count;
            char previous[sizeof(bytes)];
            ssize_t older = remaining ? read_file(RUN "/start.log.1", 0, previous, remaining, true) : 0;
            if (older > 0) {
                memmove(bytes + older, bytes, (size_t)count);
                memcpy(bytes, previous, (size_t)older);
                count += older;
            }
        }
        bytes[count] = 0;
        for (ssize_t i = 0; i < count; ++i) {
            unsigned char character = (unsigned char)bytes[i];
            if ((character < 32 && character != '\n' && character != '\t') || character > 126)
                bytes[i] = '?';
        }
        json_t *log = json_pack("{s:s}", "log", bytes);
        if (!log)
            return 4;
        int result = json_dumpf(log, stdout, JSON_COMPACT);
        json_decref(log);
        return result || putchar('\n') == EOF ? 4 : 0;
    }
    return 2;
}
