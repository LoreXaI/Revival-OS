#define _GNU_SOURCE
#include <dirent.h>
#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <jansson.h>
#include <linux/magic.h>
#include <openssl/evp.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/wait.h>
#include <unistd.h>
#include <zlib.h>

#include "app-work.h"

#ifndef APP_STATE
#define APP_STATE "/var/lib/revival-state"
#endif
#ifndef APP_TRUST
#define APP_TRUST "/etc/revival/app-signers.pem"
#endif
#ifndef APP_SWUPDATE
#define APP_SWUPDATE "/usr/libexec/revival/swupdate/swupdate"
#endif
#ifndef APP_SWUPDATE_CONFIG
#define APP_SWUPDATE_CONFIG "/etc/revival/app-swupdate.cfg"
#endif
#ifndef APP_STATE_CHECK
#define APP_STATE_CHECK "/usr/sbin/revival-state"
#endif
#ifndef APP_RUN
#define APP_RUN "/run"
#endif
#ifndef APP_UID
#define APP_UID 0
#endif
#ifndef APP_AMULE_RUNTIME
#define APP_AMULE_RUNTIME "/usr/sbin/revival-amule"
#endif
#ifndef APP_MEDIA_RUNTIME
#define APP_MEDIA_RUNTIME "/usr/sbin/revival-media"
#endif
#define APP_ROOT APP_STATE "/apps"
#define UPLOAD APP_ROOT "/staging/upload.swu"
#define SWUPDATE_TMP "TMPDIR=" APP_ROOT "/staging/verifier"
#define SWUPDATE_RUNTIME "RUNTIME_DIRECTORY=" APP_ROOT "/staging/verifier"
#define SWUPDATE_LIBS "LD_LIBRARY_PATH=/usr/libexec/revival/swupdate/lib"
#define ABI "armv5te-eabi5-softfloat-static"
#define PROFILE "offline-fixture-v1"
#define AMULE_PROFILE "amule-headless-v1"
#ifndef APP_MEDIA_ID
#define APP_MEDIA_ID "media"
#endif
#define MEDIA_PROFILE "readymedia-v1"
#define TREE_ABI "armv5te-eabi5-softfloat-glibc"
#define AMULE_LOCK APP_RUN "/revival-amule.service.lock"
#define MEDIA_LOCK APP_RUN "/revival-" APP_MEDIA_ID ".service.lock"
#define PACKAGE_LIMIT (64U * 1024U * 1024U)
#define DOCUMENT_LIMIT 4096
#define APP_LIMIT 32
#define PAYLOAD_LIMIT (16U * 1024U * 1024U)
#define TREE_LIMIT (48U * 1024U * 1024U)
#define TREE_NAME 240

enum result { INVALID=2, CONFLICT=3, UNAVAILABLE=4 };

struct entry { off_t offset; uint32_t length, crc; };
struct store { int registry, packages, data, staging; };
static int staging = -1;

static void clean_upload(void)
{
    if (staging >= 0)
        unlinkat(staging, "upload.swu", 0);
}

static _Noreturn void reject(enum result result, const char *reason)
{
    printf("{\"error\":\"%s\"}\n", reason);
    exit(result);
}

static bool child_ok(char *const args[], bool verifier)
{
    pid_t parent = getpid();
    pid_t pid = fork();
    if (pid < 0)
        return false;
    if (pid == 0) {
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) < 0 || getppid() != parent)
            _exit(126);
        int devnull = open("/dev/null", O_RDWR);
        if (devnull < 0 || dup2(devnull, STDIN_FILENO) < 0 ||
            dup2(devnull, STDOUT_FILENO) < 0 || dup2(devnull, STDERR_FILENO) < 0)
            _exit(126);
        if (devnull > STDERR_FILENO)
            close(devnull);
        char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C",
                             verifier ? SWUPDATE_TMP : NULL, verifier ? SWUPDATE_RUNTIME : NULL,
                             verifier ? SWUPDATE_LIBS : NULL, verifier ? "OPENSSL_CONF=/dev/null" : NULL, NULL};
        execve(args[0], args, env);
        _exit(127);
    }
    int status;
    pid_t waited;
    do { waited = waitpid(pid, &status, 0); } while (waited < 0 && errno == EINTR);
    return waited == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0;
}

static bool write_all(int fd, const void *buf, size_t count)
{
    const unsigned char *p = buf;
    while (count) {
        ssize_t written = write(fd, p, count);
        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return false;
        count -= (size_t)written;
        p += written;
    }
    return true;
}

static bool read_at(int fd, void *buf, size_t count, off_t offset)
{
    unsigned char *p = buf;
    while (count) {
        ssize_t got = pread(fd, p, count, offset);
        if (got < 0 && errno == EINTR)
            continue;
        if (got <= 0)
            return false;
        count -= (size_t)got;
        offset += got;
        p += got;
    }
    return true;
}

static bool private_file(int fd, mode_t mode, size_t limit)
{
    struct stat s;
    return fd >= 0 && fstat(fd, &s) == 0 && S_ISREG(s.st_mode) &&
           s.st_uid == APP_UID && s.st_nlink == 1 && (s.st_mode & 07777) == mode &&
           s.st_size > 0 && s.st_size <= (off_t)limit;
}

static int owned_directory(int parent, const char *name, bool create, mode_t mode)
{
    int fd = openat(parent, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0 && errno == ENOENT && create) {
        mode_t previous_mask = umask(0);
        int created = mkdirat(parent, name, mode);
        umask(previous_mask);
        if (created < 0 && errno != EEXIST)
            return -1;
        if (fsync(parent) < 0)
            return -1;
        fd = openat(parent, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    }
    struct stat s;
    if (fd >= 0 && (fstat(fd, &s) < 0 || s.st_uid != APP_UID || (s.st_mode & 07777) != mode)) {
        close(fd);
        errno = EPERM;
        return -1;
    }
    return fd;
}

static int private_dir(int parent, const char *name, bool create)
{
    return owned_directory(parent, name, create, 0700);
}

static struct store open_store(bool create)
{
    char *const check[] = {APP_STATE_CHECK, "require", NULL};
    if (geteuid() != APP_UID || !child_ok(check, false))
        reject(UNAVAILABLE, "state_unavailable");
    int state = private_dir(AT_FDCWD, APP_STATE, false);
    if (state < 0)
        reject(UNAVAILABLE, "state_unavailable");
    int base = private_dir(state, "apps", create);
    close(state);
    struct store store = {.registry=-1, .packages=-1, .data=-1, .staging=-1};
    if (base < 0 && errno == ENOENT && !create)
        return store;
    if (base < 0)
        reject(UNAVAILABLE, "app_store_unavailable");
    if (flock(base, (create ? LOCK_EX : LOCK_SH) | LOCK_NB) < 0)
        reject(CONFLICT, "operation_in_progress");
    store.registry = private_dir(base, "registry", create);
    if (store.registry < 0 && (create || errno != ENOENT))
        reject(UNAVAILABLE, "app_registry_unavailable");
    if (create) {
        store.packages = private_dir(base, "packages", true);
        store.data = private_dir(base, "data", true);
        store.staging = private_dir(base, "staging", true);
        if (store.packages < 0 || store.data < 0 || store.staging < 0)
            reject(UNAVAILABLE, "app_store_unavailable");
        int verifier = private_dir(store.staging, "verifier", true);
        if (verifier < 0)
            reject(UNAVAILABLE, "staging_unavailable");
        close(verifier);
    }
    /* Keep base open for the transaction; children cannot inherit the lock. */
    return store;
}

static bool valid_id(const char *id)
{
    return id && strlen(id) <= 32 && id[0] >= 'a' && id[0] <= 'z' &&
           strspn(id, "abcdefghijklmnopqrstuvwxyz0123456789-") == strlen(id);
}

static const char *string(json_t *record, const char *key)
{
    json_t *value = json_object_get(record, key);
    const char *str = json_string_value(value);
    return str && strlen(str) == json_string_length(value) ? str : NULL;
}

static bool valid_name(const char *name)
{
    if (!name || !*name || strlen(name) > 64)
        return false;
    for (const unsigned char *p = (const unsigned char *)name; *p; ++p) {
        if (*p < 32 || *p == 127)
            return false;
    }
    return true;
}

static bool version_number(const char *version, uint64_t *number)
{
    if (!version)
        return false;
    *number = 0;
    for (int i = 0; i < 3; ++i) {
        const char *start = version;
        unsigned value = 0;
        while (*version >= '0' && *version <= '9') {
            value = value * 10U + (unsigned)(*version++ - '0');
            if (value > 65535)
                return false;
        }
        if (start == version || (version - start > 1 && *start == '0') ||
            *version != (i == 2 ? '\0' : '.'))
            return false;
        *number = (*number << 16) | value;
        ++version;
    }
    return true;
}

static bool valid_version(const char *version)
{
    uint64_t ignored;
    return version_number(version, &ignored);
}

static uint64_t ordered_version(const char *version)
{
    uint64_t number = 0;
    version_number(version, &number);
    return number;
}

static bool schema_one(json_t *document)
{
    return json_integer_value(json_object_get(document, "schema")) == 1;
}

static json_t *load_record(int registry, const char *id)
{
    int fd = openat(registry, id, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0 && errno == ENOENT)
        return NULL;
    if (!private_file(fd, 0600, DOCUMENT_LIMIT))
        reject(UNAVAILABLE, "app_registry_invalid");
    json_t *doc = json_loadfd(fd, JSON_REJECT_DUPLICATES, NULL);
    close(fd);
    const char *name = string(doc, "name"), *highest = string(doc, "highest");
    const char *current = string(doc, "current"), *previous = string(doc, "previous");
    if (!schema_one(doc) || json_object_size(doc) != 5 || !valid_name(name) ||
        !valid_version(highest) || (current ? !valid_version(current) : !json_is_null(json_object_get(doc, "current"))) ||
        (previous ? !valid_version(previous) : !json_is_null(json_object_get(doc, "previous"))) ||
        (previous && (!current || !strcmp(previous, current))) ||
        ordered_version(highest) < ordered_version(current) || ordered_version(highest) < ordered_version(previous))
        reject(UNAVAILABLE, "app_registry_invalid");
    return doc;
}

static json_t *app_view(const char *id, const char *name, const char *version,
                        const char *previous, bool installed)
{
    return json_pack("{s:s,s:s,s:s?,s:s?,s:b}", "id", id, "name", name,
                     "version", version, "previous_version", previous, "installed", installed);
}

static void reply(json_t *doc)
{
    if (!doc || json_dumpf(doc, stdout, JSON_COMPACT | JSON_SORT_KEYS) < 0)
        reject(UNAVAILABLE, "output_unavailable");
    putchar('\n');
    json_decref(doc);
}

static void list_apps(void)
{
    struct store store = open_store(false);
    json_t *apps = json_array();
    if (!apps)
        reject(UNAVAILABLE, "memory_unavailable");
    if (store.registry >= 0) {
        DIR *directory = fdopendir(store.registry);
        if (!directory)
            reject(UNAVAILABLE, "app_registry_unavailable");
        struct dirent *entry;
        while ((entry = readdir(directory))) {
            if (!valid_id(entry->d_name))
                continue;
            if (json_array_size(apps) >= APP_LIMIT)
                reject(UNAVAILABLE, "app_registry_full");
            json_t *record = load_record(store.registry, entry->d_name);
            if (!record)
                reject(UNAVAILABLE, "app_registry_invalid");
            const char *version = string(record, "current");
            json_t *view = app_view(entry->d_name, string(record, "name"), version,
                                    string(record, "previous"), version != NULL);
            if (!view || json_array_append_new(apps, view) < 0)
                reject(UNAVAILABLE, "memory_unavailable");
            json_decref(record);
        }
        closedir(directory);
    }
    reply(json_pack("{s:i,s:o}", "schema", 1, "apps", apps));
}

static int spool_upload(struct store store, const char *path)
{
    int input = path ? open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK) : STDIN_FILENO;
    struct stat source;
    if (input < 0 || (path && (fstat(input, &source) < 0 || !S_ISREG(source.st_mode))))
        reject(INVALID, "package_input_invalid");
    if (unlinkat(store.staging, "upload.swu", 0) < 0 && errno != ENOENT)
        reject(UNAVAILABLE, "staging_unavailable");
    int fd = openat(store.staging, "upload.swu", O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0)
        reject(UNAVAILABLE, "staging_unavailable");
    staging = store.staging;
    if (atexit(clean_upload) != 0)
        reject(UNAVAILABLE, "staging_unavailable");
    struct statvfs space;
    if (fstatvfs(fd, &space) < 0)
        reject(UNAVAILABLE, "staging_unavailable");
    uint64_t free_bytes = (uint64_t)space.f_bavail * space.f_frsize;
    uint64_t reserved = 16U * 1024U * 1024U;
    if (free_bytes <= reserved)
        reject(UNAVAILABLE, "state_space_insufficient");
    unsigned char buffer[8192];
    size_t written = 0;
    for (;;) {
        ssize_t got = read(input, buffer, sizeof(buffer));
        if (got < 0 && errno == EINTR)
            continue;
        if (got < 0)
            reject(INVALID, "package_input_invalid");
        if (got == 0)
            break;
        written += (size_t)got;
        if (written > PACKAGE_LIMIT)
            reject(INVALID, "package_too_large");
        if (written > free_bytes - reserved)
            reject(UNAVAILABLE, "state_space_insufficient");
        if (!write_all(fd, buffer, (size_t)got))
            reject(UNAVAILABLE, "staging_write_failed");
    }
    if (path)
        close(input);
    return fd;
}

static bool hex8(const unsigned char *field, uint32_t *value)
{
    *value = 0;
    for (size_t i = 0; i < 8; ++i) {
        unsigned c = field[i];
        unsigned digit = c >= '0' && c <= '9' ? c - '0' :
                         c >= 'a' && c <= 'f' ? c - 'a' + 10 :
                         c >= 'A' && c <= 'F' ? c - 'A' + 10 : 16;
        if (digit >= 16)
            return false;
        *value = (*value << 4) | digit;
    }
    return true;
}

static off_t aligned(off_t bytes)
{
    return (bytes + 3) & ~(off_t)3;
}

static bool cpio_member(int fd, off_t *at, off_t end, char *name, size_t capacity,
                        uint32_t limit, struct entry *entry)
{
    unsigned char header[110];
    uint32_t mode, nlink, namesize, crc, bytes;
    if (!read_at(fd, header, sizeof(header), *at) || memcmp(header, "070702", 6) ||
        !hex8(header + 14, &mode) || !hex8(header + 38, &nlink) ||
        !hex8(header + 54, &bytes) || !hex8(header + 94, &namesize) || !hex8(header + 102, &crc) ||
        namesize < 2 || namesize > capacity || nlink != 1 ||
        (bytes ? (mode & ~0777U) != S_IFREG : mode != 0 || crc != 0) ||
        bytes > limit || !read_at(fd, name, namesize, *at + (off_t)sizeof(header)) ||
        name[namesize - 1] || strnlen(name, namesize) != namesize - 1)
        return false;
    entry->offset = aligned(*at + (off_t)sizeof(header) + namesize);
    entry->length = bytes;
    entry->crc = crc;
    *at = aligned(entry->offset + bytes);
    return *at <= end;
}

static bool member(int fd, off_t *at, off_t end, const char *filename,
                   uint32_t limit, struct entry *entry)
{
    char name[32];
    return cpio_member(fd, at, end, name, sizeof(name), limit, entry) &&
           strcmp(name, filename) == 0 && !!entry->length == !!limit;
}

static bool digest_member(int fd, const struct entry *entry, char hex[65])
{
    unsigned char buffer[8192], sha[32];
    unsigned length;
    uint32_t crc = 0, left = entry->length;
    off_t offset = entry->offset;
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    bool ok = ctx && EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) == 1;
    while (ok && left) {
        size_t count = left < sizeof(buffer) ? left : sizeof(buffer);
        ok = read_at(fd, buffer, count, offset) && EVP_DigestUpdate(ctx, buffer, count) == 1;
        if (ok) {
            for (size_t i = 0; i < count; ++i)
                crc += buffer[i];
            offset += (off_t)count;
            left -= (uint32_t)count;
        }
    }
    ok = ok && crc == entry->crc && EVP_DigestFinal_ex(ctx, sha, &length) == 1 && length == sizeof(sha);
    EVP_MD_CTX_free(ctx);
    if (ok) {
        const char *digits = "0123456789abcdef";
        for (size_t i = 0; i < sizeof(sha); ++i) {
            hex[i * 2] = digits[sha[i] >> 4];
            hex[i * 2 + 1] = digits[sha[i] & 15];
        }
        hex[64] = '\0';
    }
    return ok;
}

static uint32_t little_u32(const unsigned char *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static bool attribute_number(const unsigned char **p, const unsigned char *end, uint32_t *value)
{
    *value = 0;
    for (unsigned shift = 0; shift < 32 && *p < end; shift += 7) {
        unsigned byte = *(*p)++;
        if (shift == 28 && byte > 15)
            return false;
        *value |= (uint32_t)(byte & 127U) << shift;
        if (!(byte & 128U))
            return true;
    }
    return false;
}

static bool attribute_text(const unsigned char **p, const unsigned char *end)
{
    const unsigned char *zero = memchr(*p, 0, (size_t)(end - *p));
    if (!zero)
        return false;
    *p = zero + 1;
    return true;
}

static bool arm_file_attributes(const unsigned char *p, const unsigned char *end)
{
    /* Accept the single public File scope emitted by the supported toolchain. */
    if (end - p < 16 || p[0] != 'A' || little_u32(p + 1) != (size_t)(end - p - 1) ||
        memcmp(p + 5, "aeabi", 6) || p[11] != 1 || little_u32(p + 12) != (size_t)(end - p - 11))
        return false;
    p += 16;
    bool cpu_seen = false;
    while (p < end) {
        uint32_t tag, value;
        if (!attribute_number(&p, end, &tag) || tag < 4)
            return false;
        if (tag == 4 || tag == 5 || (tag > 32 && (tag & 1U))) {
            if (!attribute_text(&p, end))
                return false;
            continue;
        }
        if (!attribute_number(&p, end, &value) || (tag == 32 && !attribute_text(&p, end)))
            return false;
        if (tag == 6) {
            if (cpu_seen || (value != 4 && value != 5))
                return false;
            cpu_seen = true;
        } else if ((tag == 7 || tag == 10 || tag == 12) && value != 0) {
            return false;
        } else if (tag == 9 && value > 1) {
            return false;
        }
    }
    return cpu_seen;
}

static bool elf_armv5(int fd, const struct entry *entry, const Elf32_Ehdr *elf)
{
    if (elf->e_shnum == 0 || elf->e_shnum > 128 || elf->e_shentsize != sizeof(Elf32_Shdr) ||
        elf->e_shoff >= entry->length || sizeof(Elf32_Shdr) * elf->e_shnum > entry->length - elf->e_shoff)
        return false;
    bool found = false;
    for (size_t i = 0; i < elf->e_shnum; ++i) {
        Elf32_Shdr section;
        if (!read_at(fd, &section, sizeof(section), entry->offset + elf->e_shoff + (off_t)(i * sizeof(section))))
            return false;
        if (section.sh_type != SHT_ARM_ATTRIBUTES)
            continue;
        unsigned char attributes[DOCUMENT_LIMIT];
        if (found || section.sh_offset >= entry->length || section.sh_size > entry->length - section.sh_offset ||
            section.sh_size > sizeof(attributes) || !read_at(fd, attributes, section.sh_size, entry->offset + section.sh_offset) ||
            !arm_file_attributes(attributes, attributes + section.sh_size))
            return false;
        found = true;
    }
    return found;
}

static bool elf_header(int fd, const struct entry *entry, Elf32_Ehdr *elf)
{
    return entry->length >= sizeof(*elf) && read_at(fd, elf, sizeof(*elf), entry->offset) &&
           !memcmp(elf->e_ident, ELFMAG, SELFMAG) && elf->e_ident[EI_CLASS] == ELFCLASS32 &&
           elf->e_ident[EI_DATA] == ELFDATA2LSB && elf->e_ident[EI_VERSION] == EV_CURRENT &&
           elf->e_machine == EM_ARM && elf->e_version == EV_CURRENT &&
           (elf->e_flags & EF_ARM_EABIMASK) == EF_ARM_EABI_VER5 && !(elf->e_flags & EF_ARM_ABI_FLOAT_HARD) &&
           elf->e_ehsize == sizeof(*elf) && elf->e_phentsize == sizeof(Elf32_Phdr) &&
           elf->e_phnum > 0 && elf->e_phnum <= 64 && elf->e_phoff < entry->length &&
           sizeof(Elf32_Phdr) * elf->e_phnum <= entry->length - elf->e_phoff;
}

static bool elf_compatible(int fd, const struct entry *entry)
{
    Elf32_Ehdr elf;
    if (!elf_header(fd, entry, &elf) || elf.e_type != ET_EXEC)
        return false;
    bool entrypoint = false;
    for (size_t i = 0; i < elf.e_phnum; ++i) {
        Elf32_Phdr segment;
        if (!read_at(fd, &segment, sizeof(segment), entry->offset + elf.e_phoff + (off_t)(i * sizeof(segment))) ||
            segment.p_type == PT_INTERP || segment.p_type == PT_DYNAMIC)
            return false;
        if (segment.p_type == PT_LOAD) {
            if (segment.p_offset > entry->length || segment.p_filesz > entry->length - segment.p_offset ||
                segment.p_memsz < segment.p_filesz)
                return false;
            uint32_t point = elf.e_entry & ~1U;
            if ((segment.p_flags & PF_X) && point >= segment.p_vaddr && point - segment.p_vaddr < segment.p_filesz)
                entrypoint = true;
        }
    }
    return entrypoint && elf_armv5(fd, entry, &elf);
}

/* Launcher capabilities are chosen by firmware. They never authorize a
 * package ID, ABI, executable, runtime or dependency. */
enum work_support { LEGACY_ONLY, MANAGED_SERVICE, MANAGED_SCANNER };

static bool work_class(const char *name)
{
    return name && (!strcmp(name, "ordinary") || !strcmp(name, "background"));
}

static bool admit_work(json_t *metadata, enum work_support support, enum app_background *scope)
{
    *scope = APP_ORDINARY;
    if (schema_one(metadata))
        return json_object_size(metadata) == 7;
    json_t *work = json_object_get(metadata, "work");
    json_t *hints = json_object_get(work, "workloads");
    const char *base = string(work, "default");
    if (support == LEGACY_ONLY || json_integer_value(json_object_get(metadata, "schema")) != 2 ||
        json_object_size(metadata) != 8 || json_object_size(work) != 2 ||
        !work_class(base) || !json_is_object(hints))
        return false;
    bool service = !strcmp(base, "background");
    if (json_object_size(hints)) {
        const char *scanner = string(hints, "scanner");
        if (support != MANAGED_SCANNER || json_object_size(hints) != 1 || !work_class(scanner) ||
            (service && strcmp(scanner, base)))
            return false;
        if (!strcmp(scanner, "background"))
            *scope = APP_BACKGROUND_SCANNER;
    }
    if (service)
        *scope = APP_BACKGROUND_SERVICE;
    return true;
}

/* Preserve the v1 response format when the package made no declaration. */
static void describe_work(json_t *view, json_t *metadata)
{
    json_t *work = json_object_get(metadata, "work");
    if (work && json_object_set(view, "declared_work", work) < 0)
        reject(UNAVAILABLE, "memory_unavailable");
}

#include "amule-payload.h"

struct verified_payload {
    struct entry file;
    char revision[65];
    enum app_background scope;
};

static json_t *verify_package(int fd, const char *package, struct verified_payload *result)
{
    struct stat statbuf;
    struct entry description, signature, manifest, payload, trailer;
    off_t at = 0;
    if (!private_file(fd, 0600, PACKAGE_LIMIT) || fstat(fd, &statbuf) < 0 ||
        !member(fd, &at, statbuf.st_size, "sw-description", DOCUMENT_LIMIT, &description) ||
        !member(fd, &at, statbuf.st_size, "sw-description.sig", DOCUMENT_LIMIT, &signature) ||
        !member(fd, &at, statbuf.st_size, "manifest.json", DOCUMENT_LIMIT, &manifest))
        reject(INVALID, "package_format_invalid");
    unsigned char text[DOCUMENT_LIMIT];
    if (!read_at(fd, text, manifest.length, manifest.offset))
        reject(INVALID, "manifest_invalid");
    json_t *metadata = json_loadb((char *)text, manifest.length, JSON_REJECT_DUPLICATES, NULL);
    const char *id = string(metadata, "id"), *name = string(metadata, "name"), *version = string(metadata, "version");
    const char *abi = string(metadata, "abi"), *profile = string(metadata, "profile");
    json_t *requirements = json_object_get(metadata, "requires");
    bool amule = profile && !strcmp(profile, AMULE_PROFILE);
    bool media = profile && !strcmp(profile, MEDIA_PROFILE);
    enum work_support support = media ? MANAGED_SCANNER : amule ? MANAGED_SERVICE : LEGACY_ONLY;
    enum app_background admitted;
    if (!admit_work(metadata, support, &admitted) ||
        !valid_id(id) || !valid_name(name) || !valid_version(version) || !abi || !profile ||
        !json_is_array(requirements))
        reject(INVALID, "manifest_invalid");
    const char *requirement = json_string_value(json_array_get(requirements, 0));
    bool tree = amule || media;
    if (json_array_size(requirements) != 1 || !requirement ||
        strcmp(requirement, tree ? "revival-app-api-v2" : "revival-app-api-v1") ||
        json_string_length(json_array_get(requirements, 0)) != strlen(requirement) ||
        (tree ? strcmp(id, amule ? "amule" : APP_MEDIA_ID) || strcmp(abi, TREE_ABI) :
         !strcmp(id, "amule") || !strcmp(id, APP_MEDIA_ID) || strcmp(abi, ABI) || strcmp(profile, PROFILE)))
        reject(UNAVAILABLE, "application_incompatible");
    if (amule && access(APP_AMULE_RUNTIME, X_OK) < 0)
        reject(UNAVAILABLE, "amule_runtime_unavailable");
    if (media && access(APP_MEDIA_RUNTIME, X_OK) < 0)
        reject(UNAVAILABLE, "media_runtime_unavailable");
    const char *payload_name = tree ? "app.cpio.gz" : "app.elf";
    if (!member(fd, &at, statbuf.st_size, payload_name, PAYLOAD_LIMIT, &payload) ||
        !member(fd, &at, statbuf.st_size, "TRAILER!!!", 0, &trailer) || !zero_padding(fd, at, statbuf.st_size))
        reject(INVALID, "package_format_invalid");
    if (!tree && !elf_compatible(fd, &payload))
        reject(UNAVAILABLE, "application_incompatible");
    char manifest_sha[65], payload_sha[65];
    if (!digest_member(fd, &manifest, manifest_sha) || !digest_member(fd, &payload, payload_sha))
        reject(INVALID, "package_digest_invalid");
    char canonical[DOCUMENT_LIMIT];
    int length = snprintf(canonical, sizeof(canonical),
        "software = {\n version = \"%s\";\n files: (\n"
        "  { filename = \"manifest.json\"; type = \"dummy\"; sha256 = \"%s\"; },\n"
        "  { filename = \"%s\"; type = \"dummy\"; sha256 = \"%s\"; }\n );\n};\n",
        version, manifest_sha, payload_name, payload_sha);
    /* Match exactly before SWUpdate parses a publisher-controlled description. */
    if (length <= 0 || (uint32_t)length != description.length ||
        !read_at(fd, text, description.length, description.offset) || memcmp(text, canonical, description.length))
        reject(INVALID, "package_policy_invalid");
    int trust = open(APP_TRUST, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    int config = open(APP_SWUPDATE_CONFIG, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (!private_file(trust, 0644, 16384) || !private_file(config, 0644, 16384) ||
        access(APP_SWUPDATE, X_OK) < 0)
        reject(UNAVAILABLE, "trusted_verifier_unavailable");
    close(trust);
    close(config);
    char *const command[] = {APP_SWUPDATE, "-c", "-f", APP_SWUPDATE_CONFIG, "-i", (char *)package,
                             "-k", APP_TRUST, NULL};
    if (!child_ok(command, true))
        reject(INVALID, "package_signature_invalid");
    if (tree && !result && !app_tree(fd, &payload, -1, media))
        reject(INVALID, "application_tree_invalid");
    if (result) {
        result->file = payload;
        result->scope = admitted;
        memcpy(result->revision, payload_sha, sizeof(payload_sha));
    }
    return metadata;
}

static void publish(int registry, const char *id, const char *name, const char *current,
                    const char *previous, const char *highest)
{
    json_t *doc = json_pack("{s:i,s:s,s:s?,s:s?,s:s}", "schema", 1, "name", name, "current", current,
                            "previous", previous, "highest", highest);
    char *encoded = doc ? json_dumps(doc, JSON_COMPACT | JSON_SORT_KEYS) : NULL;
    if (doc)
        json_decref(doc);
    if (!encoded)
        reject(UNAVAILABLE, "memory_unavailable");
    if (unlinkat(registry, ".pending", 0) < 0 && errno != ENOENT)
        reject(UNAVAILABLE, "registry_write_failed");
    int fd = openat(registry, ".pending", O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (fd < 0)
        reject(UNAVAILABLE, "registry_write_failed");
    bool ok = write_all(fd, encoded, strlen(encoded)) && fsync(fd) == 0;
    free(encoded);
    if (close(fd) < 0 || !ok || renameat(registry, ".pending", registry, id) < 0 || fsync(registry) < 0)
        reject(UNAVAILABLE, "registry_write_failed");
}

static void bundle_name(char name[32], const char *version)
{
    snprintf(name, 32, "%s.swu", version);
}

static bool runtime_mount(int fd, struct stat *info, bool executable)
{
    struct statfs type;
    struct statvfs flags;
    return fstat(fd, info) == 0 && info->st_uid == APP_UID && !(info->st_mode & 0022) &&
           fstatfs(fd, &type) == 0 && type.f_type == TMPFS_MAGIC && fstatvfs(fd, &flags) == 0 &&
           (flags.f_flag & (ST_NOSUID | ST_NODEV)) == (ST_NOSUID | ST_NODEV) &&
           (!executable || !(flags.f_flag & ST_NOEXEC));
}

static int runtime_dir(const char *id, bool create)
{
    int run = open(APP_RUN, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (run < 0)
        return -1;
    struct stat run_stat, base_stat, app_stat;
    if (!create && fstatat(run, "revival-apps", &base_stat, AT_SYMLINK_NOFOLLOW) < 0 && errno == ENOENT) {
        close(run);
        errno = ENOENT;
        return -1;
    }
    if (!runtime_mount(run, &run_stat, create)) {
        close(run);
        errno = EPERM;
        return -1;
    }
    int base = owned_directory(run, "revival-apps", create, 0755);
    close(run);
    if (base < 0) {
        return -1;
    }
    if (!runtime_mount(base, &base_stat, create) || run_stat.st_dev != base_stat.st_dev) {
        close(base);
        errno = EPERM;
        return -1;
    }
    int fd = owned_directory(base, id, create, 0755);
    if (fd >= 0 && (!runtime_mount(fd, &app_stat, create) || app_stat.st_dev != base_stat.st_dev)) {
        close(fd);
        errno = EPERM;
        fd = -1;
    }
    close(base);
    return fd;
}

static void invalidate_runtime(const char *id)
{
    int directory = runtime_dir(id, false);
    if (directory < 0 && errno == ENOENT)
        return;
    if (directory < 0 || (unlinkat(directory, "app.elf", 0) < 0 && errno != ENOENT) ||
        (unlinkat(directory, ".pending", 0) < 0 && errno != ENOENT) ||
        ((!strcmp(id, "amule") || !strcmp(id, APP_MEDIA_ID)) &&
         (!remove_tree(directory, "payload") || !remove_tree(directory, ".payload.new"))))
        reject(UNAVAILABLE, "runtime_invalidation_failed");
    close(directory);
}

static void materialize(struct store store, const char *id)
{
    require_service_idle(id);
    json_auto_t *record = load_record(store.registry, id);
    const char *version = string(record, "current");
    if (!version)
        reject(CONFLICT, "app_not_installed");
    char name[32], package[sizeof(APP_ROOT) + 82];
    bundle_name(name, version);
    snprintf(package, sizeof(package), APP_ROOT "/packages/%s/%s", id, name);
    int packages = private_dir(store.packages, id, false);
    int source = packages >= 0 ? openat(packages, name, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK) : -1;
    struct verified_payload verified;
    json_auto_t *metadata = verify_package(source, package, &verified);
    struct entry payload = verified.file;
    if (strcmp(id, string(metadata, "id")) || strcmp(version, string(metadata, "version")))
        reject(INVALID, "package_identity_mismatch");
    int directory = runtime_dir(id, true);
    if (directory < 0)
        reject(UNAVAILABLE, "runtime_mount_unavailable");
    const char *profile = string(metadata, "profile");
    bool media = !strcmp(profile, MEDIA_PROFILE);
    if (media || !strcmp(profile, AMULE_PROFILE)) {
        if (!publish_app_tree(directory, source, &payload, version, media ? NULL : verified.revision,
                              media, verified.scope))
            reject(INVALID, "application_tree_invalid");
        char path[sizeof(APP_RUN) + 64];
        snprintf(path, sizeof(path), APP_RUN "/revival-apps/%s/payload", id);
        close(source);
        close(packages);
        close(directory);
        json_t *view = json_pack("{s:i,s:s,s:s,s:s}", "schema", 1, "id", id, "version", version, "path", path);
        describe_work(view, metadata);
        reply(view);
        return;
    }
    if (unlinkat(directory, ".pending", 0) < 0 && errno != ENOENT)
        reject(UNAVAILABLE, "runtime_write_failed");
    int output = openat(directory, ".pending", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (output < 0)
        reject(UNAVAILABLE, "runtime_write_failed");
    bool ok = true;
    unsigned char buffer[8192];
    for (size_t offset = 0; ok && offset < payload.length;) {
        size_t remaining = payload.length - offset;
        size_t chunk = remaining < sizeof(buffer) ? remaining : sizeof(buffer);
        ok = read_at(source, buffer, chunk, payload.offset + (off_t)offset) && write_all(output, buffer, chunk);
        offset += chunk;
    }
    ok = ok && fchmod(output, 0555) == 0;
    if (close(output) < 0 || !ok || renameat(directory, ".pending", directory, "app.elf") < 0) {
        unlinkat(directory, ".pending", 0);
        reject(UNAVAILABLE, "runtime_write_failed");
    }
    close(source);
    close(packages);
    close(directory);
    char path[sizeof(APP_RUN) + 64];
    snprintf(path, sizeof(path), APP_RUN "/revival-apps/%s/app.elf", id);
    reply(json_pack("{s:i,s:s,s:s,s:s}", "schema", 1, "id", id, "version", version, "path", path));
}

static void remove_unreferenced(int packages, const char *current, const char *previous)
{
    char keep_one[32] = "", keep_two[32] = "";
    if (current)
        bundle_name(keep_one, current);
    if (previous)
        bundle_name(keep_two, previous);
    DIR *directory = fdopendir(dup(packages));
    if (!directory)
        reject(UNAVAILABLE, "package_cleanup_failed");
    bool ok = true;
    struct dirent *entry;
    while ((entry = readdir(directory))) {
        size_t length = strlen(entry->d_name);
        if (length < 5 || length >= sizeof(keep_one) || strcmp(entry->d_name + length - 4, ".swu") ||
            !strcmp(entry->d_name, keep_one) || !strcmp(entry->d_name, keep_two))
            continue;
        char version[32];
        memcpy(version, entry->d_name, length - 4);
        version[length - 4] = '\0';
        if (valid_version(version) && unlinkat(packages, entry->d_name, 0) < 0)
            ok = false;
    }
    closedir(directory);
    if (!ok || fsync(packages) < 0)
        reject(UNAVAILABLE, "package_cleanup_failed");
}

static void app_reply(const char *id, const char *name, const char *version, const char *previous, bool installed)
{
    reply(json_pack("{s:i,s:o}", "schema", 1, "app", app_view(id, name, version, previous, installed)));
}

static void check_capacity(int registry)
{
    DIR *directory = fdopendir(dup(registry));
    if (!directory)
        reject(UNAVAILABLE, "app_registry_unavailable");
    size_t count = 0;
    struct dirent *entry;
    while ((entry = readdir(directory))) {
        if (valid_id(entry->d_name))
            ++count;
    }
    closedir(directory);
    if (count >= APP_LIMIT)
        reject(UNAVAILABLE, "app_registry_full");
}

static void receive_package(struct store store, const char *path, bool install)
{
    int fd = spool_upload(store, path);
    json_auto_t *metadata = verify_package(fd, UPLOAD, NULL);
    const char *id = string(metadata, "id"), *name = string(metadata, "name"), *version = string(metadata, "version");
    json_auto_t *record = load_record(store.registry, id);
    const char *current = string(record, "current"), *highest = string(record, "highest");
    if (!install) {
        close(fd);
        json_t *view = app_view(id, name, version, string(record, "previous"), current != NULL);
        if (!view || json_object_set(view, "abi", json_object_get(metadata, "abi")) < 0 ||
            json_object_set(view, "profile", json_object_get(metadata, "profile")) < 0 ||
            json_object_set(view, "requires", json_object_get(metadata, "requires")) < 0 ||
            json_object_set_new(view, "current_version", current ? json_string(current) : json_null()) < 0)
            reject(UNAVAILABLE, "memory_unavailable");
        describe_work(view, metadata);
        reply(json_pack("{s:i,s:o}", "schema", 1, "app", view));
        return;
    }
    require_service_idle(id);
    if (highest && (ordered_version(version) < ordered_version(highest) ||
                    (current && ordered_version(version) == ordered_version(highest))))
        reject(CONFLICT, "version_conflict");
    if (!record)
        check_capacity(store.registry);
    int packages = private_dir(store.packages, id, true), data = private_dir(store.data, id, true);
    if (packages < 0 || data < 0)
        reject(UNAVAILABLE, "app_store_unavailable");
    close(data);
    char target[32];
    bundle_name(target, version);
    if (fsync(fd) < 0 || close(fd) < 0 || renameat(store.staging, "upload.swu", packages, target) < 0 ||
        fsync(packages) < 0 || fsync(store.staging) < 0)
        reject(UNAVAILABLE, "package_install_failed");
    invalidate_runtime(id);
    publish(store.registry, id, name, version, current, version);
    remove_unreferenced(packages, version, current);
    close(packages);
    app_reply(id, name, version, current, true);
}

static void change_package(struct store store, const char *id, bool rollback)
{
    require_service_idle(id);
    json_auto_t *record = load_record(store.registry, id);
    const char *current = string(record, "current"), *previous = string(record, "previous");
    const char *name = string(record, "name"), *highest = string(record, "highest");
    if (!current || (rollback && !previous))
        reject(CONFLICT, rollback ? "rollback_unavailable" : "app_not_installed");
    int packages = private_dir(store.packages, id, false);
    if (packages < 0)
        reject(UNAVAILABLE, "app_store_unavailable");
    if (rollback) {
        char target[32], path[sizeof(APP_ROOT) + 82];
        bundle_name(target, previous);
        snprintf(path, sizeof(path), APP_ROOT "/packages/%s/%s", id, target);
        int fd = openat(packages, target, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
        json_auto_t *metadata = verify_package(fd, path, NULL);
        close(fd);
        if (strcmp(id, string(metadata, "id")) || strcmp(previous, string(metadata, "version")))
            reject(INVALID, "rollback_package_mismatch");
        name = string(metadata, "name");
        invalidate_runtime(id);
        publish(store.registry, id, name, previous, current, highest);
        app_reply(id, name, previous, current, true);
    } else {
        invalidate_runtime(id);
        publish(store.registry, id, name, NULL, NULL, highest);
        remove_unreferenced(packages, NULL, NULL);
        app_reply(id, name, NULL, NULL, false);
    }
    close(packages);
}

int main(int argc, char **argv)
{
    umask(077);
    if (argc == 2 && !strcmp(argv[1], "list")) {
        list_apps();
        return 0;
    }
    bool receive = argc >= 2 && (!strcmp(argv[1], "inspect") || !strcmp(argv[1], "install"));
    bool change = argc == 3 && (!strcmp(argv[1], "rollback") || !strcmp(argv[1], "uninstall") ||
                                !strcmp(argv[1], "materialize"));
    if ((!receive || argc > 3) && !change)
        reject(INVALID, "operation_invalid");
    if (change && !valid_id(argv[2]))
        reject(INVALID, "app_id_invalid");
    struct store store = open_store(true);
    if (receive)
        receive_package(store, argc == 3 ? argv[2] : NULL, !strcmp(argv[1], "install"));
    else if (!strcmp(argv[1], "materialize"))
        materialize(store, argv[2]);
    else
        change_package(store, argv[2], !strcmp(argv[1], "rollback"));
    return 0;
}
