/* Signed application trees. All file creation is relative to a private RAM directory. */
static bool zero_padding(int fd, off_t start, off_t end)
{
    unsigned char padding[511];
    if (start > end || end - start > (off_t)sizeof(padding) ||
        !read_at(fd, padding, (size_t)(end - start), start))
        return false;
    for (off_t i = 0; i < end - start; ++i)
        if (padding[i])
            return false;
    return true;
}

static bool inflate_tree(int source, const struct entry *entry, int output, off_t *length)
{
    z_stream gz = {0};
    if (inflateInit2(&gz, 16 + MAX_WBITS) != Z_OK)
        return false;
    unsigned char in[8192], out[32768];
    uint32_t remaining = entry->length;
    off_t offset = entry->offset;
    bool ok = false;
    for (;;) {
        if (!gz.avail_in && remaining) {
            unsigned count = remaining < sizeof(in) ? remaining : sizeof(in);
            if (!read_at(source, in, count, offset))
                break;
            gz.next_in = in;
            gz.avail_in = count;
            remaining -= count;
            offset += count;
        }
        gz.next_out = out;
        gz.avail_out = sizeof(out);
        int status = inflate(&gz, Z_NO_FLUSH);
        unsigned written = sizeof(out) - gz.avail_out;
        if (gz.total_out > TREE_LIMIT || !write_all(output, out, written))
            break;
        if (status == Z_STREAM_END) {
            ok = !remaining && !gz.avail_in && gz.total_out > 0;
            break;
        }
        if (status != Z_OK || (!remaining && !gz.avail_in && !written))
            break;
    }
    *length = (off_t)gz.total_out;
    inflateEnd(&gz);
    return ok;
}

/* The inner archive contains regular files only and is sorted by path. */
static bool app_path(const char *path, bool *executable, bool *library, unsigned *required, bool media)
{
    const char *name = strchr(path, '/');
    if (!name || path[strlen(path) - 1] == '/')
        return false;
    unsigned depth = 1;
    for (const char *p = path; *p; ++p) {
        if (*p == '/') {
            if (++depth > 8 || p[1] == '.' || p[1] == '/' || !p[1])
                return false;
        } else if (!strchr("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.+", *p)) {
            return false;
        }
    }
    *executable = !strncmp(path, "bin/", 4);
    *library = !strncmp(path, "lib/", 4);
    if (*executable) {
        if (media) {
            if (strcmp(path, "bin/minidlnad"))
                return false;
            *required |= 1U;
            return true;
        }
        const char *const names[] = {"amuled", "amuleapi", "amulecmd", "ed2k"};
        for (size_t i = 0; i < sizeof(names) / sizeof(*names); ++i) {
            if (!strcmp(name + 1, names[i])) {
                *required |= 1U << i;
                return true;
            }
        }
        return false;
    }
    if (*library)
        return depth == 2 && !strncmp(name + 1, "lib", 3) && strstr(name + 1, ".so");
    if (!strncmp(path, "licenses/", 9)) {
        if (media)
            *required |= 2U;
        return true;
    }
    return !media && !strncmp(path, "share/", 6);
}

static bool app_dynamic_elf(int fd, const struct entry *entry, bool library)
{
    Elf32_Ehdr elf;
    if (!elf_header(fd, entry, &elf) ||
        (library ? elf.e_type != ET_DYN : (elf.e_type != ET_EXEC && elf.e_type != ET_DYN)))
        return false;
    bool interpreted = false, dynamic = false;
    for (size_t i = 0; i < elf.e_phnum; ++i) {
        Elf32_Phdr segment;
        if (!read_at(fd, &segment, sizeof(segment), entry->offset + elf.e_phoff + (off_t)(i * sizeof(segment))) ||
            segment.p_offset > entry->length || segment.p_filesz > entry->length - segment.p_offset)
            return false;
        if (segment.p_type == PT_DYNAMIC)
            dynamic = true;
        if (segment.p_type == PT_INTERP) {
            const char loader[] = "/lib/ld-linux.so.3";
            char address[sizeof(loader)];
            if (library || interpreted || segment.p_filesz != sizeof(address) ||
                !read_at(fd, address, sizeof(address), entry->offset + segment.p_offset) ||
                memcmp(address, loader, sizeof(loader)))
                return false;
            interpreted = true;
        }
    }
    return dynamic && interpreted != library && elf_armv5(fd, entry, &elf);
}

static bool extract_member(int root, char *path, int source, const struct entry *entry, mode_t mode)
{
    int current = dup(root);
    char *next;
    while (current >= 0 && (next = strchr(path, '/'))) {
        *next = '\0';
        int child = owned_directory(current, path, true, 0755);
        close(current);
        current = child;
        path = next + 1;
    }
    if (current < 0)
        return false;
    int output = openat(current, path, O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    close(current);
    if (output < 0)
        return false;
    bool ok = true;
    unsigned char data[8192];
    for (uint32_t at = 0; ok && at < entry->length;) {
        size_t count = entry->length - at;
        if (count > sizeof(data))
            count = sizeof(data);
        ok = read_at(source, data, count, entry->offset + at) && write_all(output, data, count);
        at += (uint32_t)count;
    }
    ok = ok && fchmod(output, mode) == 0;
    return close(output) == 0 && ok;
}

static int compare_paths(const void *first, const void *second)
{
    return strcmp(first, second);
}

static bool clear_ancestors(char *path, const void *paths, size_t count)
{
    for (char *separator = strchr(path, '/'); separator; separator = strchr(separator + 1, '/')) {
        *separator = '\0';
        bool conflict = bsearch(path, paths, count, TREE_NAME, compare_paths) != NULL;
        *separator = '/';
        if (conflict)
            return false;
    }
    return true;
}

static bool app_tree(int source, const struct entry *entry, int root, bool media)
{
    enum { FILE_LIMIT = 1024 };
    int archive = memfd_create("revival-app-tree", MFD_CLOEXEC);
    off_t at = 0, bytes = 0;
    bool ok = false;
    unsigned required = 0, web = 0;
    if (archive < 0)
        return false;
    char (*paths)[TREE_NAME] = calloc(FILE_LIMIT, sizeof(*paths));
    if (paths && inflate_tree(source, entry, archive, &bytes)) {
        for (size_t count = 0; count <= FILE_LIMIT; ++count) {
            struct entry file;
            char path[TREE_NAME];
            if (!cpio_member(archive, &at, bytes, path, sizeof(path), PAYLOAD_LIMIT, &file))
                break;
            if (!strcmp(path, "TRAILER!!!")) {
                bool complete = media ? required == 3U : (required & 7U) == 7U && web == 7U;
                ok = !file.length && complete && zero_padding(archive, at, bytes);
                break;
            }
            bool executable, library;
            if (count == FILE_LIMIT || !file.length ||
                (count && strcmp(paths[count - 1], path) >= 0) || !clear_ancestors(path, paths, count) ||
                !app_path(path, &executable, &library, &required, media) ||
                ((executable || library) && !app_dynamic_elf(archive, &file, library)))
                break;
            if (!strcmp(path, "share/amuleapi-static/index.html")) web |= 1U;
            if (!strcmp(path, "share/amuleapi-static/js/api.js")) web |= 2U;
            if (!strcmp(path, "share/amuleapi-static/css/revival.css")) web |= 4U;
            memcpy(paths[count], path, strlen(path) + 1);
            if (root >= 0 && !extract_member(root, path, archive, &file, executable ? 0555 : 0444))
                break;
        }
    }
    free(paths);
    close(archive);
    return ok;
}

static bool remove_tree(int parent, const char *name)
{
    int fd = openat(parent, name, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return errno == ENOENT;
    DIR *dir = fdopendir(fd);
    if (!dir) {
        close(fd);
        return false;
    }
    bool ok = true;
    struct dirent *entry;
    while (ok && (entry = readdir(dir))) {
        const char *path = entry->d_name;
        struct stat info;
        if (!strcmp(path, ".") || !strcmp(path, ".."))
            continue;
        ok = fstatat(fd, path, &info, AT_SYMLINK_NOFOLLOW) == 0 &&
            (S_ISDIR(info.st_mode) ? remove_tree(fd, path) : unlinkat(fd, path, 0) == 0);
    }
    closedir(dir);
    return ok && unlinkat(parent, name, AT_REMOVEDIR) == 0;
}

static bool publish_app_tree(int directory, int source, const struct entry *file, const char *version,
                             const char *revision, bool media, json_t *work)
{
    if (!remove_tree(directory, ".payload.new"))
        return false;
    int target = owned_directory(directory, ".payload.new", true, 0755);
    if (target < 0)
        return false;
    bool ok = app_tree(source, file, target, media);
    if (ok) {
        int fd = openat(target, ".version", O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL | O_NOFOLLOW, 0444);
        ok = fd >= 0 && write_all(fd, version, strlen(version)) && write_all(fd, "\n", 1);
        if (fd >= 0 && close(fd) < 0)
            ok = false;
    }
    /* Only these fixed values can cross into the jail. Never publish package
     * supplied arguments, paths or scheduler settings. */
    if (ok && work) {
        const char *scanner = string(json_object_get(work, "workloads"), "scanner");
        const char *scope = !strcmp(string(work, "default"), "background") ? "service\n" :
                            scanner && !strcmp(scanner, "background") ? "scanner\n" : NULL;
        if (scope) {
            int fd = openat(target, ".background", O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
            ok = fd >= 0 && write_all(fd, scope, strlen(scope)) && fchmod(fd, 0444) == 0;
            if (fd >= 0 && close(fd) < 0)
                ok = false;
        }
    }
    if (ok && revision) {
        /* Publish the verified payload digest atomically with the asset tree.
         * The observer reads it without access to the private package store. */
        int fd = openat(target, ".asset-revision", O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
        ok = fd >= 0 && write_all(fd, revision, strlen(revision)) && write_all(fd, "\n", 1) &&
             fchmod(fd, 0444) == 0;
        if (fd >= 0 && close(fd) < 0)
            ok = false;
    }
    close(target);
    if (ok && remove_tree(directory, "payload") && renameat(directory, ".payload.new", directory, "payload") == 0)
        return true;
    (void)remove_tree(directory, ".payload.new");
    return false;
}

static void require_service_idle(const char *id)
{
    const bool media = !strcmp(id, "media");
    if (!media && strcmp(id, "amule"))
        return;
    int lock = open(media ? MEDIA_LOCK : AMULE_LOCK, O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    struct stat info;
    if (lock < 0 || fstat(lock, &info) < 0 || info.st_uid != APP_UID || !S_ISREG(info.st_mode) ||
        (info.st_mode & 07777) != 0600 || info.st_nlink != 1)
        reject(UNAVAILABLE, media ? "media_lock_unavailable" : "amule_lock_unavailable");
    if (flock(lock, LOCK_EX | LOCK_NB) < 0)
        reject(CONFLICT, media ? "media_stop_required" : "amule_stop_required");
    /* Held until this manager transaction exits. */
}
