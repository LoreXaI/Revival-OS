#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64

#include <blkid/blkid.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <jansson.h>
#include <limits.h>
#include <linux/fs.h>
#include <linux/magic.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/rsa.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/sysmacros.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>
#include <zlib.h>

#ifndef BLKGETDISKSEQ
#define BLKGETDISKSEQ _IOR(0x12, 128, uint64_t)
#endif

enum { SECTOR = 512, CHUNK = 1024 * 1024, HASH = 32, UUID = 36, MANIFEST_MAX = 16384 };
#define ROOT_BYTES (128ULL * CHUNK)
#define STATE_BYTES (256ULL * CHUNK)
#define SWU_BYTES (96ULL * CHUNK)
#define PLATFORM "qnap-ts419p-plus-armv5"
#define LINUX_FS "0fc63daf-8483-4772-8e79-3d69d8477de4"
#ifndef SWUPDATE_BINARY
#define SWUPDATE_BINARY "/usr/libexec/revival/swupdate/swupdate"
#endif
#ifndef SWUPDATE_CONFIG
#define SWUPDATE_CONFIG "/etc/revival/app-swupdate.cfg"
#endif

struct part { uint64_t offset, bytes; const char *partuuid; };
struct release {
    uint64_t bytes;
    const char *disk_guid, *root_uuid, *state_uuid;
    struct part root, state;
    unsigned char candidate[HASH], rollback[HASH];
};
struct target { int disk; uint64_t sequence; char name[32]; };
static unsigned char buffer[CHUNK];
static const char *const dossier[] = {"release.json", "release.sig", "candidate.ext4.gz", "rollback.ext4.gz"};
static int unfinished = -1;
static const char *pending_files[4];
static size_t pending_count;

static void clear_partial(void)
{
    for (size_t i = 0; i < pending_count; ++i)
        unlinkat(unfinished, pending_files[i], 0);
}

static void failure(const char *reason)
{
    fprintf(stderr, "Revival USB: %s\n", reason);
    exit(EXIT_FAILURE);
}

static int protected_mode(const struct stat *info)
{
    return info->st_uid == 0 && !(info->st_mode & 0022);
}

static int ram_type(const struct statfs *fs)
{
    return (uint32_t)fs->f_type == RAMFS_MAGIC || (uint32_t)fs->f_type == TMPFS_MAGIC;
}

static int root_in_ram(void)
{
    struct statfs current, init;
    return !statfs("/", &current) && ram_type(&current) &&
           !statfs("/proc/1/root", &init) && ram_type(&init);
}

static int safe_input(int directory, const char *name, uint64_t limit, uint64_t *length)
{
    int fd = openat(directory, name, O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    struct stat info;
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) || !protected_mode(&info) ||
        info.st_nlink != 1 || info.st_size <= 0 || (uint64_t)info.st_size > limit) {
        fprintf(stderr, "Revival USB: invalid protected input file %.200s\n", name);
        exit(EXIT_FAILURE);
    }
    *length = (uint64_t)info.st_size;
    return fd;
}

static int protected_file(int directory, const char *name, uint64_t limit, uint64_t *length)
{
    int fd = safe_input(directory, name, limit, length);
    struct statfs fs;
    if (fstatfs(fd, &fs) || !ram_type(&fs)) failure("expected a protected input file in RAM");
    return fd;
}

static void read_exact(int fd, void *data, size_t count, uint64_t offset)
{
    unsigned char *p = data;
    while (count) {
        ssize_t got = pread(fd, p, count, (off_t)offset);
        if (got < 0 && errno == EINTR) continue;
        if (got <= 0) failure("short or failed read");
        p += got;
        count -= (size_t)got;
        offset += (size_t)got;
    }
}

static void write_exact(int fd, const unsigned char *data, size_t count, uint64_t offset)
{
    while (count) {
        ssize_t written = pwrite(fd, data, count, (off_t)offset);
        if (written < 0 && errno == EINTR) continue;
        if (written <= 0) failure("p1 write failed. Use the signed rollback in rescue");
        data += written;
        count -= (size_t)written;
        offset += (size_t)written;
    }
}

static void digest(int fd, uint64_t start, uint64_t length, unsigned char hash[HASH],
                   unsigned char (*chunks)[HASH])
{
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (!ctx || EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1) failure("could not start SHA-256");
    for (uint64_t offset = 0; offset < length; offset += CHUNK) {
        size_t count = length - offset > CHUNK ? CHUNK : (size_t)(length - offset);
        read_exact(fd, buffer, count, start + offset);
        if (EVP_DigestUpdate(ctx, buffer, count) != 1 ||
            (chunks && !EVP_Digest(buffer, count, chunks[offset / CHUNK], NULL, EVP_sha256(), NULL)))
            failure("SHA-256 calculation failed");
    }
    if (EVP_DigestFinal_ex(ctx, hash, NULL) != 1) failure("could not finish SHA-256");
    EVP_MD_CTX_free(ctx);
}

static json_t *verified_manifest(int directory, const char *key_path, int ram)
{
    uint64_t length, signature_length, key_length;
    int manifest = safe_input(directory, "release.json", MANIFEST_MAX, &length);
    int signature = safe_input(directory, "release.sig", 64, &signature_length);
    int key = ram ? protected_file(AT_FDCWD, key_path, 8192, &key_length) :
                    safe_input(AT_FDCWD, key_path, 8192, &key_length);
    char fd_name[64], bundle_path[PATH_MAX], opened_key[PATH_MAX];
    snprintf(fd_name, sizeof(fd_name), "/proc/self/fd/%d", directory);
    if (!realpath(fd_name, bundle_path)) failure("could not resolve the RAM bundle path");
    snprintf(fd_name, sizeof(fd_name), "/proc/self/fd/%d", key);
    size_t base = strlen(bundle_path);
    if (!realpath(fd_name, opened_key) || !strcmp(bundle_path, "/") ||
        (!strncmp(bundle_path, opened_key, base) && opened_key[base] == '/'))
        failure("trusted key must be provisioned outside the bundle");

    unsigned char bytes[MANIFEST_MAX], sig[64];
    if (signature_length != sizeof(sig)) failure("expected a detached Ed25519 signature");
    read_exact(manifest, bytes, (size_t)length, 0);
    read_exact(signature, sig, sizeof(sig), 0);
    close(manifest);
    close(signature);
    FILE *pem = fdopen(key, "rb");
    EVP_PKEY *public_key = pem ? PEM_read_PUBKEY(pem, NULL, NULL, NULL) : NULL;
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (!public_key || EVP_PKEY_base_id(public_key) != EVP_PKEY_ED25519 || !ctx ||
        EVP_DigestVerifyInit(ctx, NULL, NULL, NULL, public_key) != 1 ||
        EVP_DigestVerify(ctx, sig, sizeof(sig), bytes, (size_t)length) != 1)
        failure("release signature verification failed");
    EVP_MD_CTX_free(ctx);
    EVP_PKEY_free(public_key);
    fclose(pem);
    json_t *parsed = json_loadb((char *)bytes, (size_t)length, JSON_REJECT_DUPLICATES, NULL);
    if (!json_is_object(parsed)) failure("invalid signed release manifest");
    return parsed;
}

static const char *string(json_t *data, const char *name)
{
    json_t *value = json_object_get(data, name);
    const char *text = json_string_value(value);
    if (!text || !*text || strlen(text) != json_string_length(value)) failure("invalid signed text field");
    return text;
}

static uint64_t number(json_t *data, const char *name)
{
    json_t *value = json_object_get(data, name);
    if (!json_is_integer(value) || json_integer_value(value) <= 0) failure("invalid signed number field");
    return (uint64_t)json_integer_value(value);
}

static int hex_digit(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    failure("invalid signed hexadecimal field");
    return 0;
}

static const char *uuid(json_t *data, const char *name)
{
    const char *text = string(data, name);
    if (strlen(text) != UUID) failure("invalid signed UUID");
    for (int i = 0; i < UUID; ++i) {
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (text[i] != '-') failure("invalid signed UUID");
        } else {
            (void)hex_digit(text[i]);
        }
    }
    return text;
}

static void signed_hash(json_t *data, const char *name, unsigned char out[HASH])
{
    const char *text = string(data, name);
    if (strlen(text) != 2 * HASH) failure("invalid image SHA-256");
    for (size_t i = 0; i < HASH; ++i)
        out[i] = (unsigned char)((hex_digit(text[2 * i]) << 4) + hex_digit(text[2 * i + 1]));
}

static struct part signed_part(json_t *data, const char *name)
{
    json_t *part = json_object_get(data, name);
    if (json_object_size(part) != 3) failure("invalid signed GPT entry");
    return (struct part){number(part, "offset"), number(part, "bytes"), uuid(part, "partuuid")};
}

static struct release release_info(json_t *data)
{
    struct utsname kernel;
    if (uname(&kernel) || json_object_size(data) != 7 || number(data, "format") != 1 ||
        strcmp(string(data, "platform"), PLATFORM) || strcmp(string(data, "kernel_release"), kernel.release))
        failure("signed platform or running kernel release does not match");
    json_t *layout = json_object_get(data, "layout");
    json_t *images = json_object_get(data, "images");
    if (json_object_size(layout) != 4 || json_object_size(images) != 2)
        failure("expected the signed two-partition update format");
    struct release out = {
        .bytes = number(layout, "bytes"), .disk_guid = uuid(layout, "disk_guid"),
        .root_uuid = uuid(data, "root_uuid"), .state_uuid = uuid(data, "state_uuid"),
        .root = signed_part(layout, "p1"), .state = signed_part(layout, "p2"),
    };
    if (out.root.bytes != ROOT_BYTES || out.state.bytes != STATE_BYTES ||
        out.bytes % SECTOR || out.root.offset < 34 * SECTOR || out.root.offset % SECTOR ||
        out.state.offset % SECTOR || out.root.offset + ROOT_BYTES > out.state.offset ||
        out.state.offset + STATE_BYTES + 34 * SECTOR > out.bytes ||
        !strcmp(out.root.partuuid, out.state.partuuid) || !strcmp(out.root_uuid, out.state_uuid))
        failure("signed layout is outside the supported root and state geometry");
    signed_hash(images, "candidate", out.candidate);
    signed_hash(images, "rollback", out.rollback);
    return out;
}

static void check_boot_uuid(const char *expected)
{
    uint64_t length;
    char actual[UUID + 1];
    int config = protected_file(AT_FDCWD, "/etc/revival/usb-root-uuid", sizeof(actual), &length);
    if (length != sizeof(actual)) failure("invalid RootFS1 USB UUID setting");
    read_exact(config, actual, sizeof(actual), 0);
    close(config);
    if (actual[UUID] != '\n' || memcmp(actual, expected, UUID))
        failure("the manifest root UUID does not match the RootFS1 boot setting");
}

static int attribute(const char *name, const char *key, char *out, size_t size)
{
    char path[PATH_MAX];
    snprintf(path, sizeof(path), "/sys/class/block/%s/%s", name, key);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    ssize_t count = read(fd, out, size);
    close(fd);
    if (count < 2 || count >= (ssize_t)size || out[count - 1] != '\n') return 0;
    out[count - 1] = 0;
    return 1;
}

static int usb_parent(const char *name)
{
    char syspath[PATH_MAX], path[PATH_MAX], link[PATH_MAX], bus[PATH_MAX];
    snprintf(syspath, sizeof(syspath), "/sys/class/block/%s", name);
    if (!realpath(syspath, path) || strncmp(path, "/sys/devices/", 13)) return 0;
    while (strcmp(path, "/sys/devices")) {
        if (strlen(path) + sizeof("/subsystem") >= sizeof(link)) return 0;
        strcpy(link, path);
        strcat(link, "/subsystem");
        if (realpath(link, bus) && !strcmp(bus, "/sys/bus/usb")) return 1;
        *strrchr(path, '/') = 0;
    }
    return 0;
}

static int open_block(const char *name, int mode)
{
    char identity[32], extra, node[PATH_MAX];
    unsigned maj, min;
    if (!attribute(name, "dev", identity, sizeof(identity)) ||
        sscanf(identity, "%u:%u%c", &maj, &min, &extra) != 2) return -1;
    snprintf(node, sizeof(node), "/dev/%s", name);
    int fd = open(node, mode | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0 && errno == ENOENT) {
        char temporary[] = "/tmp/revival-usb-node.XXXXXX";
        struct statfs fs;
        if (statfs("/tmp", &fs) || !ram_type(&fs)) failure("private device nodes require /tmp in RAM");
        if (!mkdtemp(temporary)) failure("could not create private RAM device directory");
        snprintf(node, sizeof(node), "%s/device", temporary);
        if (!mknod(node, S_IFBLK | 0600, makedev(maj, min))) {
            fd = open(node, mode | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
            unlink(node);
        }
        rmdir(temporary);
    }
    struct stat st;
    if (fd >= 0 && (fstat(fd, &st) || !S_ISBLK(st.st_mode) || st.st_rdev != makedev(maj, min))) {
        close(fd);
        return -1;
    }
    return fd;
}

static int matches(const char *actual, const char *wanted)
{
    return actual && !strcmp(actual, wanted);
}

static int partition_matches(blkid_partlist parts, int index, const struct part *expected)
{
    blkid_partition p = blkid_partlist_get_partition_by_partno(parts, index);
    return p && matches(blkid_partition_get_uuid(p), expected->partuuid) &&
           matches(blkid_partition_get_type_string(p), LINUX_FS) &&
           (uint64_t)blkid_partition_get_start(p) == expected->offset / SECTOR &&
           (uint64_t)blkid_partition_get_size(p) == expected->bytes / SECTOR;
}

static uint64_t little_endian(const unsigned char *data, size_t count)
{
    uint64_t value = 0;
    for (size_t i = 0; i < count; ++i)
        value |= (uint64_t)data[i] << (8 * i);
    return value;
}

static void standard_gpt(int disk, uint64_t bytes)
{
    unsigned char head[SECTOR], tail[SECTOR];
    read_exact(disk, head, SECTOR, SECTOR);
    read_exact(disk, tail, SECTOR, bytes - SECTOR);
    if (memcmp(head, "EFI PART", 8) || memcmp(tail, "EFI PART", 8) ||
        little_endian(head + 72, 8) != 2 || little_endian(tail + 72, 8) != bytes / SECTOR - 33 ||
        little_endian(head + 80, 4) != 128 || little_endian(tail + 80, 4) != 128 ||
        little_endian(head + 84, 4) != 128 || little_endian(tail + 84, 4) != 128)
        failure("expected standard primary and backup GPT windows");
}

static int disk_matches(int fd, const struct release *release)
{
    uint64_t bytes;
    int sector_size;
    if (ioctl(fd, BLKGETSIZE64, &bytes) || bytes != release->bytes ||
        ioctl(fd, BLKSSZGET, &sector_size) || sector_size != SECTOR) return 0;
    blkid_probe probe = blkid_new_probe();
    if (!probe) failure("could not allocate GPT probe");
    blkid_partlist parts = blkid_probe_set_device(probe, fd, 0, 0) ? NULL : blkid_probe_get_partitions(probe);
    blkid_parttable table = parts ? blkid_partlist_get_table(parts) : NULL;
    int result = table && matches(blkid_parttable_get_type(table), "gpt") &&
                 matches(blkid_parttable_get_id(table), release->disk_guid) &&
                 blkid_partlist_numof_partitions(parts) == 2 &&
                 partition_matches(parts, 1, &release->root) && partition_matches(parts, 2, &release->state);
    blkid_free_probe(probe);
    return result;
}

static struct target find_usb(const struct release *release)
{
    struct target target = {.disk = -1};
    DIR *block = opendir("/sys/class/block");
    if (!block) failure("sysfs block inventory is unavailable");
    struct dirent *entry;
    while ((entry = readdir(block))) {
        const char *name = entry->d_name;
        size_t length = strlen(name);
        if (strncmp(name, "sd", 2) || length < 3 || length >= sizeof(target.name) - 1 ||
            strspn(name + 2, "abcdefghijklmnopqrstuvwxyz") != length - 2 || !usb_parent(name)) continue;
        int fd = open_block(name, O_RDONLY);
        if (fd < 0) failure("could not examine one USB block device");
        if (disk_matches(fd, release)) {
            if (target.disk >= 0) failure("more than one USB matches the signed layout");
            if (ioctl(fd, BLKGETDISKSEQ, &target.sequence)) failure("USB disk generation is unavailable");
            target.disk = fd;
            memcpy(target.name, name, length + 1);
        } else {
            close(fd);
        }
    }
    closedir(block);
    if (target.disk < 0) failure("no USB matches the signed GPT and partition identifiers");
    return target;
}

static int open_part(const struct target *target, const struct part *part, int index, int mode)
{
    char name[sizeof(target->name) + 2], value[32], expected[32];
    snprintf(name, sizeof(name), "%s%d", target->name, index);
    snprintf(expected, sizeof(expected), "%" PRIu64, part->offset / SECTOR);
    if (!usb_parent(name) || !attribute(name, "start", value, sizeof(value)) || strcmp(value, expected))
        failure("USB partition start does not match the signed layout");
    int fd = open_block(name, mode | O_EXCL);
    uint64_t size, sequence;
    if (fd < 0 || ioctl(fd, BLKGETSIZE64, &size) || size != part->bytes ||
        ioctl(fd, BLKGETDISKSEQ, &sequence) || sequence != target->sequence)
        failure("USB partition is in use, missing, or no longer belongs to the verified disk");
    return fd;
}

static int ext4_uuid(int fd, const char *expected)
{
    blkid_probe probe = blkid_new_probe();
    if (!probe) failure("could not allocate filesystem probe");
    const char *type = NULL, *found_uuid = NULL;
    int result = !blkid_probe_set_device(probe, fd, 0, 0) &&
                 !blkid_probe_enable_partitions(probe, 0) &&
                 !blkid_probe_set_superblocks_flags(probe, BLKID_SUBLKS_TYPE | BLKID_SUBLKS_UUID) &&
                 !blkid_do_safeprobe(probe) && !blkid_probe_lookup_value(probe, "TYPE", &type, NULL) &&
                 !blkid_probe_lookup_value(probe, "UUID", &found_uuid, NULL) &&
                 matches(type, "ext4") && matches(found_uuid, expected);
    blkid_free_probe(probe);
    return result;
}

static int bundle_directory(const char *path, int ram, int output)
{
    int fd = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    struct stat info;
    struct statfs fs;
    if (fd < 0 || fstat(fd, &info) || !protected_mode(&info) ||
        (output && (info.st_mode & 0777) != 0700) || fstatfs(fd, &fs) ||
        (ram ? !ram_type(&fs) : fs.f_type != EXT4_SUPER_MAGIC))
        failure("expected a protected bundle directory on the selected filesystem");
    if (output) {
        DIR *directory = fdopendir(dup(fd));
        if (!directory) failure("could not read the staging directory");
        struct dirent *entry;
        while ((entry = readdir(directory))) {
            if (strcmp(entry->d_name, ".") && strcmp(entry->d_name, ".."))
                failure("staging directory is not empty");
        }
        closedir(directory);
        unfinished = fd;
        if (atexit(clear_partial)) failure("could not register staging cleanup");
    }
    return fd;
}

static int create_output(int directory, const char *name)
{
    int fd = openat(directory, name, O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (fd < 0 || pending_count == sizeof(pending_files) / sizeof(*pending_files))
        failure("could not create a private staging file");
    pending_files[pending_count++] = name;
    return fd;
}

static void copy_member(int input, uint64_t start, uint64_t length, int output)
{
    for (uint64_t cursor = 0; cursor < length;) {
        size_t count = length - cursor > CHUNK ? CHUNK : (size_t)(length - cursor);
        read_exact(input, buffer, count, start + cursor);
        write_exact(output, buffer, count, cursor);
        cursor += count;
    }
    if (fsync(output) || close(output)) failure("could not flush a staged file");
}

static unsigned inflate_image(int directory, const char *name, const char *uuid_text,
                              const unsigned char expected[HASH], int output)
{
    uint64_t size, read_total = 0, produced = 0;
    int fd = safe_input(directory, name, SWU_BYTES, &size);
    unsigned char input[65536], hash[HASH], superblock[1024];
    z_stream gzip = {0};
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (!ctx || EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1 ||
        inflateInit2(&gzip, 16 + MAX_WBITS) != Z_OK)
        failure("could not initialize compressed root verification");
    int result;
    do {
        if (!gzip.avail_in && read_total < size) {
            size_t count = size - read_total > sizeof(input) ? sizeof(input) : (size_t)(size - read_total);
            read_exact(fd, input, count, read_total);
            read_total += count;
            gzip.next_in = input;
            gzip.avail_in = (unsigned)count;
        }
        gzip.next_out = buffer;
        gzip.avail_out = sizeof(buffer);
        result = inflate(&gzip, Z_NO_FLUSH);
        size_t count = sizeof(buffer) - gzip.avail_out;
        if ((result != Z_OK && result != Z_STREAM_END) || produced + count > ROOT_BYTES ||
            EVP_DigestUpdate(ctx, buffer, count) != 1)
            failure("compressed root is invalid or exceeds the fixed root size");
        if (produced < 2048 && produced + count > 1024) {
            uint64_t start = produced > 1024 ? produced : 1024;
            uint64_t end = produced + count < 2048 ? produced + count : 2048;
            memcpy(superblock + start - 1024, buffer + start - produced, (size_t)(end - start));
        }
        if (output >= 0) write_exact(output, buffer, count, produced);
        produced += count;
    } while (result == Z_OK);
    if (produced != ROOT_BYTES || read_total != size || gzip.avail_in ||
        EVP_DigestFinal_ex(ctx, hash, NULL) != 1 || memcmp(hash, expected, HASH))
        failure("decompressed root bytes do not match the signed manifest");
    EVP_MD_CTX_free(ctx);
    inflateEnd(&gzip);
    close(fd);
    if (little_endian(superblock + 0x38, 2) != 0xef53)
        failure("decompressed root lacks the ext4 superblock");
    for (size_t i = 0, offset = 0; i < 16; ++i) {
        if (uuid_text[offset] == '-') ++offset;
        unsigned char byte = (unsigned char)((hex_digit(uuid_text[offset]) << 4) + hex_digit(uuid_text[offset + 1]));
        if (superblock[0x68 + i] != byte) failure("decompressed root UUID differs from the signed manifest");
        offset += 2;
    }
    if (output >= 0 && close(output)) failure("could not close the verified RAM image");
    /* RootFS1 still uses the signed UUID and descriptor. The ext4 volume name
     * advertises userspace state support inside the authenticated root bytes. */
    static const char samba_v2[16] = "revival-smb-v2";
    return memcmp(superblock + 0x78, samba_v2, sizeof(samba_v2)) ? 1 : 2;
}

static void verify_normal_source(int bundle, const struct release *release)
{
    struct target usb = find_usb(release);
    struct statfs filesystem;
    struct statvfs flags;
    struct stat mounted_root, mounted_state, raw_root, raw_state;
    char name[sizeof(usb.name) + 2];
    snprintf(name, sizeof(name), "%s%d", usb.name, 1);
    int root = open_block(name, O_RDONLY);
    snprintf(name, sizeof(name), "%s%d", usb.name, 2);
    int state = open_block(name, O_RDONLY);
    unsigned char hash[HASH];
    if (root < 0 || state < 0 || stat("/", &mounted_root) || fstat(bundle, &mounted_state) ||
        fstat(root, &raw_root) || fstat(state, &raw_state) || statvfs("/", &flags) ||
        !(flags.f_flag & ST_RDONLY) || fstatfs(bundle, &filesystem) || filesystem.f_type != EXT4_SUPER_MAGIC ||
        mounted_root.st_dev != raw_root.st_rdev || mounted_state.st_dev != raw_state.st_rdev ||
        !ext4_uuid(root, release->root_uuid) || !ext4_uuid(state, release->state_uuid))
        failure("preflight requires the signed USB p1 running read-only and its p2 staging area");
    standard_gpt(usb.disk, release->bytes);
    digest(root, 0, release->root.bytes, hash, NULL);
    if (memcmp(hash, release->rollback, HASH)) failure("existing p1 is not the signed rollback image");
    close(root);
    close(state);
    close(usb.disk);
}

/* Emit only after both source checks or the complete write/readback. */
static void report_images(json_t *manifest)
{
    json_t *images = json_object_get(manifest, "images");
    printf("REVIVAL_IMAGES %s %s %s\n", string(manifest, "kernel_release"),
           string(images, "candidate"), string(images, "rollback"));
}

static void preflight(int bundle, const char *key)
{
    json_auto_t *manifest = verified_manifest(bundle, key, 0);
    struct release release = release_info(manifest);
    verify_normal_source(bundle, &release);
    unsigned candidate = inflate_image(bundle, dossier[2], release.root_uuid, release.candidate, -1);
    unsigned rollback = inflate_image(bundle, dossier[3], release.root_uuid, release.rollback, -1);
    puts("PASS signed system manifest, candidate and recovery roots, current p1 and p2 layout");
    printf("REVIVAL_SAMBA_FORMATS %u %u\n", candidate, rollback);
    report_images(manifest);
}

static void stage_bundle(int rollback, const char *source, const char *destination, const char *key)
{
    struct statvfs flags;
    int bundle = bundle_directory(source, 0, 0);
    if (fstatvfs(bundle, &flags) || !(flags.f_flag & ST_RDONLY))
        failure("the staged p2 bundle must be read from its read-only rescue mount");
    int target = bundle_directory(destination, 1, 1);
    json_auto_t *manifest = verified_manifest(bundle, key, 1);
    struct release release = release_info(manifest);
    check_boot_uuid(release.root_uuid);
    if (!rollback) inflate_image(bundle, dossier[3], release.root_uuid, release.rollback, -1);
    inflate_image(bundle, dossier[rollback ? 3 : 2], release.root_uuid,
                  rollback ? release.rollback : release.candidate,
                  create_output(target, rollback ? "rollback.ext4" : "candidate.ext4"));
    for (size_t i = 0; i < 2; ++i) {
        uint64_t length;
        int file = safe_input(bundle, dossier[i], i ? 64 : MANIFEST_MAX, &length);
        copy_member(file, 0, length, create_output(target, dossier[i]));
        close(file);
    }
    pending_count = 0;
    close(target);
    close(bundle);
    puts("PASS verified system image staged in RAM");
}

struct cpio_member { uint64_t start, length; uint32_t crc; };

static uint32_t cpio_field(const unsigned char *field)
{
    uint32_t value = 0;
    for (size_t i = 0; i < 8; ++i) {
        int c = field[i];
        if (c >= 'A' && c <= 'F') c += 'a' - 'A';
        value = (value << 4) + (unsigned)hex_digit((char)c);
    }
    return value;
}

static uint64_t aligned(uint64_t bytes)
{
    return (bytes + 3) & ~UINT64_C(3);
}

static struct cpio_member cpio_member(int fd, uint64_t *at, uint64_t end,
                                      const char *name, uint64_t limit)
{
    unsigned char header[110], actual[32];
    read_exact(fd, header, sizeof(header), *at);
    uint32_t namesize = cpio_field(header + 94), mode = cpio_field(header + 14);
    uint64_t length = cpio_field(header + 54);
    uint32_t crc = cpio_field(header + 102);
    if (memcmp(header, "070702", 6) || namesize != strlen(name) + 1 || namesize > sizeof(actual) ||
        cpio_field(header + 38) != 1 || length > limit ||
        (limit ? (mode & ~0777U) != S_IFREG || !length : mode || crc))
        failure("system SWU member format or order is invalid");
    read_exact(fd, actual, namesize, *at + sizeof(header));
    if (memcmp(actual, name, namesize)) failure("unexpected system SWU member");
    struct cpio_member member = {aligned(*at + sizeof(header) + namesize), length, crc};
    *at = aligned(member.start + length);
    if (*at > end) failure("system SWU member is truncated");
    return member;
}

static void check_descriptor(const unsigned char *description, size_t length,
                             unsigned char expected[4][HASH])
{
    const char prefix[] = "software = {\n version = \"1.0\";\n files: (\n";
    const char suffix[] = " );\n};\n";
    size_t cursor = sizeof(prefix) - 1;
    if (length < cursor || memcmp(description, prefix, cursor))
        failure("system SWU descriptor profile is invalid");
    for (size_t i = 0; i < 4; ++i) {
        char line[128];
        size_t count = (size_t)snprintf(line, sizeof(line), "  { filename = \"%s\"; type = \"dummy\"; sha256 = \"", dossier[i]);
        const char *ending = i == 3 ? "\"; }\n" : "\"; },\n";
        size_t tail = strlen(ending);
        if (length - cursor < count + 2 * HASH + tail || memcmp(description + cursor, line, count))
            failure("system SWU descriptor allows only the four declared dummy members");
        cursor += count;
        for (size_t byte = 0; byte < HASH; ++byte) {
            expected[i][byte] = (unsigned char)((hex_digit((char)description[cursor]) << 4) +
                                                hex_digit((char)description[cursor + 1]));
            cursor += 2;
        }
        if (memcmp(description + cursor, ending, tail)) failure("invalid system SWU member descriptor");
        cursor += tail;
    }
    if (length - cursor != sizeof(suffix) - 1 || memcmp(description + cursor, suffix, sizeof(suffix) - 1))
        failure("system SWU descriptor has unexpected directives");
}

static void run_swupdate(int archive, const char *rsa_key)
{
    char tmp[] = "/run/revival-swu.XXXXXX", archive_path[64], tmp_env[96], runtime_env[96];
    if (!mkdtemp(tmp)) failure("could not create private SWUpdate runtime");
    snprintf(archive_path, sizeof(archive_path), "/proc/self/fd/%d", archive);
    snprintf(tmp_env, sizeof(tmp_env), "TMPDIR=%s", tmp);
    snprintf(runtime_env, sizeof(runtime_env), "RUNTIME_DIRECTORY=%s", tmp);
    pid_t pid = fork();
    if (pid == 0) {
        if (fcntl(archive, F_SETFD, 0) < 0) _exit(126);
        char *const args[] = {SWUPDATE_BINARY, "-c", "-f", SWUPDATE_CONFIG,
                              "-i", archive_path, "-k", (char *)rsa_key, NULL};
        char *const env[] = {"PATH=/usr/bin:/bin", "LC_ALL=C", tmp_env, runtime_env,
                             "LD_LIBRARY_PATH=/usr/libexec/revival/swupdate/lib", "OPENSSL_CONF=/dev/null", NULL};
        execve(args[0], args, env);
        _exit(127);
    }
    int status;
    pid_t waited = -1;
    if (pid > 0) do { waited = waitpid(pid, &status, 0); } while (waited < 0 && errno == EINTR);
    int runtime = open(tmp, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (runtime >= 0) {
        unlinkat(runtime, "swupdateprog", 0);
        unlinkat(runtime, "sockinstctrl", 0);
        close(runtime);
    }
    rmdir(tmp);
    if (pid < 0 || waited != pid || !WIFEXITED(status) || WEXITSTATUS(status))
        failure("SWUpdate could not verify the signed system envelope");
}

static void verify_descriptor(int fd, struct cpio_member signature, const unsigned char *descriptor,
                              size_t length, const char *key_path)
{
    uint64_t key_length;
    int key = safe_input(AT_FDCWD, key_path, 8192, &key_length);
    FILE *pem = fdopen(key, "rb");
    EVP_PKEY *public_key = pem ? PEM_read_PUBKEY(pem, NULL, NULL, NULL) : NULL;
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    EVP_PKEY_CTX *key_ctx = NULL;
    unsigned char bytes[4096];
    read_exact(fd, bytes, (size_t)signature.length, signature.start);
    if (!public_key || EVP_PKEY_base_id(public_key) != EVP_PKEY_RSA || !ctx ||
        EVP_DigestVerifyInit(ctx, &key_ctx, EVP_sha256(), NULL, public_key) != 1 ||
        EVP_PKEY_CTX_set_rsa_padding(key_ctx, RSA_PKCS1_PADDING) != 1 ||
        EVP_DigestVerify(ctx, bytes, (size_t)signature.length, descriptor, length) != 1)
        failure("system SWU descriptor RSA signature failed");
    EVP_MD_CTX_free(ctx);
    EVP_PKEY_free(public_key);
    fclose(pem);
}

static void extract_member(int fd, struct cpio_member member, int output, const unsigned char expected[HASH])
{
    uint32_t crc = 0;
    unsigned char hash[HASH];
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (!ctx || EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1)
        failure("could not initialize SWU member verification");
    for (uint64_t cursor = 0; cursor < member.length;) {
        size_t count = member.length - cursor > CHUNK ? CHUNK : (size_t)(member.length - cursor);
        read_exact(fd, buffer, count, member.start + cursor);
        for (size_t i = 0; i < count; ++i) crc += buffer[i];
        if (EVP_DigestUpdate(ctx, buffer, count) != 1) failure("could not hash system SWU member");
        write_exact(output, buffer, count, cursor);
        cursor += count;
    }
    if (crc != member.crc || EVP_DigestFinal_ex(ctx, hash, NULL) != 1 || memcmp(hash, expected, HASH))
        failure("system SWU member changed during staging");
    EVP_MD_CTX_free(ctx);
    if (fsync(output) || close(output)) failure("could not sync system SWU member");
}

static void unpack_bundle(const char *archive, int destination, const char *rsa_key)
{
    uint64_t length, at = 0;
    int fd = safe_input(AT_FDCWD, archive, SWU_BYTES, &length);
    struct cpio_member descriptor = cpio_member(fd, &at, length, "sw-description", 4096);
    struct cpio_member signature = cpio_member(fd, &at, length, "sw-description.sig", 4096);
    const uint64_t limits[] = {MANIFEST_MAX, 64, SWU_BYTES, SWU_BYTES};
    struct cpio_member members[4];
    for (size_t i = 0; i < 4; ++i) members[i] = cpio_member(fd, &at, length, dossier[i], limits[i]);
    (void)cpio_member(fd, &at, length, "TRAILER!!!", 0);
    unsigned char bytes[4096], expected[4][HASH];
    if (length - at > 511) failure("unexpected trailing data in system SWU");
    read_exact(fd, bytes, (size_t)(length - at), at);
    for (uint64_t i = 0; i < length - at; ++i)
        if (bytes[i]) failure("unexpected trailing data in system SWU");
    read_exact(fd, bytes, (size_t)descriptor.length, descriptor.start);
    check_descriptor(bytes, (size_t)descriptor.length, expected);
    verify_descriptor(fd, signature, bytes, (size_t)descriptor.length, rsa_key);
    run_swupdate(fd, rsa_key);
    for (size_t i = 0; i < 4; ++i)
        extract_member(fd, members[i], create_output(destination, dossier[i]), expected[i]);
    close(fd);
}

static void install_image(int input, int output, uint64_t bytes, unsigned char (*chunks)[HASH])
{
    for (uint64_t offset = 0; offset < bytes; offset += CHUNK) {
        unsigned char checksum[HASH];
        if (bytes - offset < CHUNK) failure("aligned root image length required");
        read_exact(input, buffer, CHUNK, offset);
        if (!EVP_Digest(buffer, CHUNK, checksum, NULL, EVP_sha256(), NULL) ||
            memcmp(checksum, chunks[offset / CHUNK], HASH))
            failure("RAM image changed during update. Use the signed rollback in rescue");
        write_exact(output, buffer, CHUNK, offset);
    }
    if (fdatasync(output) || ioctl(output, BLKFLSBUF)) failure("could not flush p1 for an independent readback");
}

int main(int argc, char **argv)
{
    if (geteuid()) failure("administrator access is required");
    if (!OPENSSL_init_crypto(OPENSSL_INIT_NO_LOAD_CONFIG, NULL)) failure("could not initialize OpenSSL");
    if (argc == 6 && !strcmp(argv[1], "prepare") && argv[4][0] == '/' && argv[5][0] == '/') {
        int destination = bundle_directory(argv[3], 0, 1);
        unpack_bundle(argv[2], destination, argv[4]);
        preflight(destination, argv[5]);
        if (fsync(destination)) failure("could not sync the verified system dossier");
        pending_count = 0;
        close(destination);
        return EXIT_SUCCESS;
    }
    if (argc == 4 && !strcmp(argv[1], "preflight") && argv[3][0] == '/') {
        int directory = bundle_directory(argv[2], 0, 0);
        preflight(directory, argv[3]);
        close(directory);
        return EXIT_SUCCESS;
    }
    if (!root_in_ram()) failure("a RAM root is required for rescue operations");
    if (!access("/proc/mdstat", F_OK) || errno != ENOENT) failure("Linux MD must be inactive in rescue");
    if (argc == 6 && !strcmp(argv[1], "stage") && argv[5][0] == '/' &&
        (!strcmp(argv[2], "install") || !strcmp(argv[2], "rollback"))) {
        stage_bundle(!strcmp(argv[2], "rollback"), argv[3], argv[4], argv[5]);
        return EXIT_SUCCESS;
    }
    if (argc != 4 || (strcmp(argv[1], "check") && strcmp(argv[1], "install") && strcmp(argv[1], "rollback")) ||
        argv[3][0] != '/') failure("usage: usb-release-rescue check|install|rollback RAM_BUNDLE ABSOLUTE_TRUSTED_KEY");
    int check = !strcmp(argv[1], "check"), rollback = !strcmp(argv[1], "rollback");
    int bundle = bundle_directory(argv[2], 1, 0);

    json_auto_t *manifest = verified_manifest(bundle, argv[3], 1);
    struct release release = release_info(manifest);
    check_boot_uuid(release.root_uuid);
    const unsigned char *wanted = rollback ? release.rollback : release.candidate;
    uint64_t length;
    int image = protected_file(bundle, rollback ? "rollback.ext4" : "candidate.ext4", release.root.bytes, &length);
    if (length != release.root.bytes || !ext4_uuid(image, release.root_uuid)) failure("signed root image UUID or size differs");
    unsigned char hash[HASH], chunks[ROOT_BYTES / CHUNK][HASH];
    digest(image, 0, length, hash, chunks);
    if (memcmp(hash, wanted, HASH)) failure("root image bytes do not match the signed manifest");

    struct target usb = find_usb(&release);
    int state = open_part(&usb, &release.state, 2, O_RDONLY);
    int root = open_part(&usb, &release.root, 1, check ? O_RDONLY : O_RDWR);
    if (!disk_matches(usb.disk, &release) || !ext4_uuid(state, release.state_uuid))
        failure("the USB layout or state filesystem does not match");
    standard_gpt(usb.disk, release.bytes);
    if (!rollback) {
        digest(root, 0, length, hash, NULL);
        if (memcmp(hash, release.rollback, HASH)) failure("existing p1 is not the signed rollback image");
    }
    printf("Verified USB layout %s (%s), p1 %" PRIu64 " bytes, kernel and release signature\n",
           usb.name, release.disk_guid, length);
    if (!check) {
        enum { GPT_WINDOW = 34 * SECTOR };
        unsigned char preserved[3][HASH];
        digest(state, 0, release.state.bytes, preserved[0], NULL);
        digest(usb.disk, 0, GPT_WINDOW, preserved[1], NULL);
        digest(usb.disk, release.bytes - GPT_WINDOW, GPT_WINDOW, preserved[2], NULL);
        install_image(image, root, length, chunks);
        digest(root, 0, length, hash, NULL);
        if (memcmp(hash, wanted, HASH) || !ext4_uuid(root, release.root_uuid)) failure("p1 readback failed. Use the signed rollback in rescue");
        if (ioctl(state, BLKFLSBUF) || ioctl(usb.disk, BLKFLSBUF)) failure("could not independently reread p2 and GPT");
        digest(state, 0, release.state.bytes, hash, NULL);
        if (memcmp(hash, preserved[0], HASH)) failure("p2 changed during update");
        digest(usb.disk, 0, GPT_WINDOW, hash, NULL);
        if (memcmp(hash, preserved[1], HASH)) failure("primary GPT window changed during update");
        digest(usb.disk, release.bytes - GPT_WINDOW, GPT_WINDOW, hash, NULL);
        if (memcmp(hash, preserved[2], HASH) || !disk_matches(usb.disk, &release))
            failure("backup GPT window or layout changed during update");
        puts("PASS p1 readback, p2 contents and both GPT windows");
        report_images(manifest);
    }
    close(root);
    close(state);
    close(usb.disk);
    close(image);
    close(bundle);
    return EXIT_SUCCESS;
}
