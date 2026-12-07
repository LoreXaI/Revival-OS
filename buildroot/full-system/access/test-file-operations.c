#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "file-operations.h"

#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static void file(int parent, const char *name, const char *contents)
{
    int fd = openat(parent, name, O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL, 0600);
    assert(fd >= 0);
    assert(write(fd, contents, strlen(contents)) == (ssize_t)strlen(contents));
    assert(!close(fd));
}

static void expect(int parent, const char *name, const char *contents)
{
    int fd = openat(parent, name, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    assert(fd >= 0);
    char buffer[32];
    assert(read(fd, buffer, sizeof(buffer)) == (ssize_t)strlen(contents));
    assert(!memcmp(buffer, contents, strlen(contents)));
    assert(!close(fd));
}

static json_t *find_item(json_t *page, const char *name)
{
    size_t index;
    json_t *item;
    json_array_foreach(json_object_get(page, "entries"), index, item) {
        if (!strcmp(json_string_value(json_object_get(item, "name")), name))
            return item;
    }
    return NULL;
}

static void inspect_permissions(int root)
{
    json_t *page = revival_files_list(root, "data", "", 0, true);
    assert(page);
    assert(json_is_true(json_object_get(page, "writable")));
    assert(json_is_null(json_object_get(page, "next_offset")));
    json_t *ordinary = find_item(page, "original");
    assert(ordinary && json_is_true(json_object_get(ordinary, "can_rename")));
    assert(json_is_false(json_object_get(ordinary, "can_receive")));
    json_t *folder = find_item(page, "dest");
    assert(folder && json_is_true(json_object_get(folder, "can_receive")));
    json_t *link = find_item(page, "outside-link");
    assert(link && !strcmp(json_string_value(json_object_get(link, "kind")), "link"));
    assert(json_is_false(json_object_get(link, "can_receive")));
    json_t *special = find_item(page, "pipe");
    assert(special && !strcmp(json_string_value(json_object_get(special, "kind")), "other"));
    assert(json_is_false(json_object_get(special, "can_delete")));
    assert(!find_item(page, "invalid\nname"));
    assert(json_integer_value(json_object_get(find_item(page, "sparse"), "size")) == 5LL * 1024 * 1024 * 1024);
    json_decref(page);

    page = revival_files_list(root, "data", "", 0, false);
    assert(page && json_is_false(json_object_get(page, "writable")));
    assert(json_is_false(json_object_get(find_item(page, "original"), "can_delete")));
    assert(json_is_false(json_object_get(find_item(page, "dest"), "can_receive")));
    json_decref(page);
}

static void test_pagination(int root)
{
    assert(!mkdirat(root, "many", 0700));
    int directory = openat(root, "many", O_PATH | O_DIRECTORY | O_CLOEXEC);
    assert(directory >= 0);
    enum { COUNT = 173 };
    bool seen[COUNT] = {false};
    for (unsigned index = 0; index < COUNT; index++) {
        char name[16];
        snprintf(name, sizeof(name), "%u", index);
        file(directory, name, "");
    }
    assert(!close(directory));

    size_t offset = 0;
    size_t seen_count = 0;
    for (unsigned visits = 0; visits < 4; visits++) {
        json_t *page = revival_files_list(root, "data", "many", offset, true);
        assert(page);
        assert(json_is_false(json_object_get(page, "truncated")));
        size_t index;
        json_t *entry;
        json_array_foreach(json_object_get(page, "entries"), index, entry) {
            const char *name = json_string_value(json_object_get(entry, "name"));
            char *end;
            unsigned long number = strtoul(name, &end, 10);
            assert(*name && !*end && number < COUNT && !seen[number]);
            seen[number] = true;
            seen_count++;
        }
        json_t *next = json_object_get(page, "next_offset");
        if (json_is_null(next)) {
            json_decref(page);
            break;
        }
        size_t following = json_integer_value(next);
        assert(following > offset);
        offset = following;
        json_decref(page);
    }
    assert(seen_count == COUNT);
    assert(!revival_files_list(root, "data", "", REVIVAL_FILES_MAX_OFFSET, true) && errno == EINVAL);
}

static void test_refusals(int root)
{
    const char *paths[] = { "../outside", "/tmp", "dest/..", "dest//sub", "./dest", "dest/", NULL };
    for (size_t index = 0; paths[index]; index++) {
        assert(!revival_files_list(root, "data", paths[index], 0, true) && errno == EINVAL);
        assert(revival_files_mutate(root, "move", "", "original", paths[index], NULL, true) == -1 && errno == EINVAL);
    }
    assert(revival_files_mutate(root, "rename", "", "original", NULL, "../outside", true) == -1 && errno == EINVAL);
    assert(revival_files_mutate(root, "delete", "", "", NULL, NULL, true) == -1 && errno == EINVAL);
    assert(revival_files_mutate(AT_FDCWD, "delete", "", "original", NULL, NULL, true) == -1 && errno == EINVAL);
    assert(revival_files_mutate(root, "delete", "", "original", NULL, NULL, false) == -1 && errno == EROFS);
    assert(revival_files_mutate(root, "delete", "", "pipe", NULL, NULL, true) == -1 && errno == EOPNOTSUPP);
    assert(revival_files_mutate(root, "delete", "", "missing", NULL, NULL, true) == -1 && errno == ENOENT);
    assert(revival_files_mutate(root, "delete", "", "nonempty", NULL, NULL, true) == -1 && errno == ENOTEMPTY);
    assert(revival_files_mutate(root, "move", "", "tree", "tree/sub", NULL, true) == -1 && errno == EINVAL);

    json_t *page = revival_files_list(root, "data", "outside-link", 0, true);
    assert(!page && (errno == ELOOP || errno == ENOTDIR));
    assert(revival_files_mutate(root, "delete", "outside-link", "private", NULL, NULL, true) == -1);
    assert(errno == ELOOP || errno == ENOTDIR);
    assert(revival_files_mutate(root, "move", "", "original", "outside-link", NULL, true) == -1);
    assert(errno == ELOOP || errno == ENOTDIR);
}

static void test_permissions(int root, int destination)
{
    if (!geteuid())
        return;
    assert(!fchmod(destination, 0500));
    json_t *page = revival_files_list(root, "data", "dest", 0, true);
    assert(page && json_is_false(json_object_get(page, "writable")));
    assert(json_is_false(json_object_get(find_item(page, "hidden"), "can_move")));
    json_decref(page);
    assert(revival_files_mutate(root, "move", "", "original", "dest", NULL, true) == -1 && errno == EACCES);
    assert(revival_files_mutate(root, "move", "dest", "hidden", "", NULL, true) == -1 && errno == EACCES);
    assert(!fchmod(destination, 0700));
}

static void test_mkdir(int root)
{
    assert(revival_files_mutate(root, "mkdir", "", "denied", NULL, NULL, false) == -1 && errno == EROFS);
    assert(revival_files_mutate(root, "mkdir", "", "new", NULL, "unused", true) == -1 && errno == EINVAL);
    assert(revival_files_mutate(root, "mkdir", "", "nested/name", NULL, NULL, true) == -1 && errno == EINVAL);
    assert(revival_files_mutate(root, "mkdir", "outside-link", "not-created", NULL, NULL, true) == -1);
    assert(errno == ELOOP || errno == ENOTDIR);

    mode_t previous_mask = umask(077);
    assert(!revival_files_mutate(root, "mkdir", "dest", "Nuova cartella", NULL, NULL, true));
    assert(umask(previous_mask) == 077);
    struct stat created;
    assert(!fstatat(root, "dest/Nuova cartella", &created, AT_SYMLINK_NOFOLLOW));
    assert(S_ISDIR(created.st_mode) && (created.st_mode & 0777) == 0755);
    assert(revival_files_mutate(root, "mkdir", "dest", "Nuova cartella", NULL, NULL, true) == -1 && errno == EEXIST);
    assert(revival_files_mutate(root, "mkdir", "", "original", NULL, NULL, true) == -1 && errno == EEXIST);
    expect(root, "original", "original file\n");
    json_t *page = revival_files_list(root, "data", "dest/Nuova cartella", 0, true);
    assert(page && json_is_true(json_object_get(page, "writable")));
    assert(json_array_size(json_object_get(page, "entries")) == 0);
    json_decref(page);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    int fixture = open(argv[1], O_PATH | O_DIRECTORY | O_CLOEXEC);
    assert(fixture >= 0);
    assert(!mkdirat(fixture, "data", 0700));
    assert(!mkdirat(fixture, "outside", 0700));
    int root = openat(fixture, "data", O_PATH | O_DIRECTORY | O_CLOEXEC);
    int outside = openat(fixture, "outside", O_PATH | O_DIRECTORY | O_CLOEXEC);
    assert(root >= 0 && outside >= 0);
    assert(!mkdirat(root, "dest", 0700));
    assert(!mkdirat(root, "nonempty", 0700));
    assert(!mkdirat(root, "empty", 0700));
    assert(!mkdirat(root, "tree", 0700));
    assert(!mkdirat(root, "tree/sub", 0700));
    int destination = openat(root, "dest", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    assert(destination >= 0);
    file(root, "original", "original file\n");
    file(destination, "hidden", "hidden file\n");
    file(root, "collision", "another file\n");
    file(root, "nonempty/item", "child\n");
    file(root, "invalid\nname", "invisible\n");
    file(outside, "private", "private file\n");
    int sparse = openat(root, "sparse", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    assert(sparse >= 0 && !ftruncate(sparse, 5LL * 1024 * 1024 * 1024) && !close(sparse));
    assert(!symlinkat("../outside", root, "outside-link"));
    assert(!mkfifoat(root, "pipe", 0600));

    inspect_permissions(root);
    test_refusals(root);
    test_permissions(root, destination);
    test_mkdir(root);
    assert(revival_files_mutate(root, "rename", "", "original", NULL, "collision", true) == -1 && errno == EEXIST);
    assert(!strcmp(revival_files_error(errno), "name_conflict"));
    expect(root, "original", "original file\n");
    expect(root, "collision", "another file\n");
    assert(!revival_files_mutate(root, "rename", "", "original", NULL, "Caffè e tè", true));
    assert(!revival_files_mutate(root, "move", "", "Caffè e tè", "dest", NULL, true));
    expect(destination, "Caffè e tè", "original file\n");
    assert(!revival_files_mutate(root, "delete", "dest", "Caffè e tè", NULL, NULL, true));
    assert(!revival_files_mutate(root, "delete", "", "empty", NULL, NULL, true));
    assert(!revival_files_mutate(root, "rename", "", "outside-link", NULL, "link-only", true));
    assert(!revival_files_mutate(root, "delete", "", "link-only", NULL, NULL, true));
    expect(outside, "private", "private file\n");
    test_pagination(root);
    assert(!close(destination) && !close(outside) && !close(root) && !close(fixture));
    puts("PASS isolated file listing, pagination, POSIX permissions, confinement, mkdir, rename, move and delete");
    return 0;
}
