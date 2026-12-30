/* SPDX-License-Identifier: GPL-3.0-or-later
 * RAID1-BBL-02. Read-only MD v1 metadata witness. Only the trusted offline
 * wrapper checks whole-device provenance, admission and MD lifecycle.
 * save/verify/reconcile require both components exclusively and never open them for write.
 */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/fs.h>
#include <openssl/sha.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

enum { PAGE = 4096, REGION = 2 * PAGE, SECTOR = 512, MANIFEST = 512 };
enum action { PLAN, SAVE, VERIFY, RECONCILE };
enum status { UNSUPPORTED, RISK, LEGACY, READY, MIXED };
static const char *const names[] = { "unsupported", "risk", "legacy", "ready", "mixed" };
static const char *const files[] = { "role0.bin", "role1.bin" };

struct member {
    uint64_t sectors, super;
    unsigned role, version;
    bool identified, reserved;
    unsigned char *region;  /* proposed log then superblock */
};
struct pair {
    struct member members[2], *role[2];
    char uuid[36], token[65];
};

static uint16_t u16(const unsigned char *p)
{
    return (uint16_t)p[0] | (uint16_t)p[1] << 8;
}

static uint32_t u32(const unsigned char *p)
{
    return u16(p) | ((uint32_t)u16(p + 2) << 16);
}

static uint64_t u64(const unsigned char *p)
{
    return u32(p) | ((uint64_t)u32(p + 4) << 32);
}

static bool zeros(const unsigned char *p, size_t n)
{
    return !*p && !memcmp(p, p + 1, n - 1);
}

static bool blank(const unsigned char *p)
{
    return (*p == 0 || *p == 255) && !memcmp(p, p + 1, PAGE - 1);
}

static bool hash(const unsigned char *p, size_t len, char dst[65])
{
    unsigned char out[SHA256_DIGEST_LENGTH];
    if (!SHA256(p, len, out))
        return false;
    for (size_t i = 0; i < sizeof(out); ++i)
        snprintf(dst + 2 * i, 3, "%02x", (unsigned)out[i]);
    return true;
}

/* Linux 6.12.119 drivers/md/md.c calc_sb_1_csum, including odd max_dev. */
static bool checksum(const unsigned char *sb, uint32_t max)
{
    if (max < 2 || max > (PAGE - 256) / 2)
        return false;
    unsigned end = 256 + max * 2;
    uint64_t sum = 0;
    for (unsigned i = 0; i + 4 <= end; i += 4)
        if (i != 216)
            sum += u32(sb + i);
    if (end & 2)
        sum += u16(sb + end - 2);
    return u32(sb + 216) == (uint32_t)((uint32_t)sum + (sum >> 32));
}

static bool exact(int fd, void *p, size_t len, uint64_t sector)
{
    ssize_t n;
    do
        n = pread(fd, p, len, (off_t)(sector * SECTOR));
    while (n < 0 && errno == EINTR);
    return n == (ssize_t)len;
}

static bool geometry(int fd, struct stat *st, uint64_t *sectors)
{
    uint64_t bytes;
    if (fstat(fd, st))
        return false;
#ifdef BBL_META_FIXTURE
    /* Separate host-only binary. It rejects every block device. */
    if (!S_ISREG(st->st_mode) || st->st_size < 0)
        return false;
    bytes = (uint64_t)st->st_size;
#else
    int logical;
    if (!S_ISBLK(st->st_mode) || ioctl(fd, BLKSSZGET, &logical) || logical != SECTOR ||
        ioctl(fd, BLKGETSIZE64, &bytes))
        return false;
#endif
    if (bytes > INT64_MAX || bytes < 128 * SECTOR || bytes % SECTOR)
        return false;
    *sectors = bytes / SECTOR;
    return true;
}

static bool md1(const unsigned char *p)
{
    return u32(p) == 0xa92b4efc && u32(p + 4) == 1;
}

/* Reject competing v1 headers, even when only one checksum is valid. */
static bool inspect(int fd, struct member *m, bool *risk, bool live)
{
    unsigned char *log = m->region, *sb = log + PAGE;
    uint64_t tail = (m->sectors - 16) & ~UINT64_C(7);
    /* MD v1.1 lives at sector zero. An ambiguous pair must not reach
     * mdadm --assemble, even with matching array UUIDs. Reuse the aligned
     * buffer so the data prefix never enters the witness or its digest. */
    if (!exact(fd, log, PAGE, 0))
        return false;
    bool at_zero = md1(log);
    if (!exact(fd, sb, PAGE, tail) || !exact(fd, log, PAGE, 8))
        return false;
    if (at_zero || md1(sb) == md1(log))
        return true;
    if (md1(log)) {
        m->version = 12;
        m->super = 8;
        memcpy(sb, log, PAGE);
    } else {
        m->version = 10;
        m->super = tail;
    }
    uint32_t max = u32(sb + 220), number = u32(sb + 160);
    uint32_t feature = u32(sb + 8);
    if (!checksum(sb, max) || u64(sb + 144) != m->super ||
        u32(sb + 72) != 1 || u32(sb + 92) != 2 || number >= max ||
        zeros(sb + 16, 16) || zeros(sb + 168, 16) ||
        u32(sb + 12) || !zeros(sb + 224, 32))
        goto invalid;
    m->identified = true;
    /* MD sets resync_offset to 0 on active writes. This is informational
     * only for the mounted planning path. Cold checks require MaxSector. */
    uint64_t sync = u64(sb + 208);
    if ((feature & 8) || (sync != UINT64_MAX && (!live || sync)) || u32(sb + 164))
        *risk = true;
    if (feature & ~UINT32_C(1) || u32(sb + 76) || u32(sb + 88) ||
        u32(sb + 124) || sb[184] || !u64(sb + 200))
        goto invalid;
    unsigned seen = 0;
    for (unsigned i = 0; i < max; ++i) {
        unsigned r = u16(sb + 256 + 2 * i);
        if (r == 0xffff)
            continue;
        if (r > 1 || (seen & (1u << r)))
            goto invalid;
        seen |= 1u << r;
    }
    m->role = u16(sb + 256 + 2 * number);
    if (seen != 3 || m->role > 1)
        goto invalid;
    uint64_t used = u64(sb + 80), data = u64(sb + 128), avail = u64(sb + 136);
    uint32_t off = u32(sb + 188), bitmap = u32(sb + 96);
    if (used < 10 || (used & 1) || used > avail || data > m->sectors ||
        avail > m->sectors - data || sb[185])
        goto invalid;
    m->reserved = off != 0;
    if (u16(sb + 186) != (m->reserved ? 8 : 0))
        goto invalid;
    uint64_t start;
    if (m->version == 10) {
        start = tail - 8;
        if (data || used > start || avail > tail || (off && off != UINT32_C(0xfffffff8)))
            goto invalid;
        if (feature & 1) {
            uint32_t distance = 0u - bitmap;
            if (distance < 16 || distance > tail - used || distance % 8)
                goto invalid;
        } else if (bitmap) {
            goto invalid;
        }
    } else {
        /* Recognition only. No migration of 1.2 or internal bitmaps. */
        start = 24;
        if (data < start + 8 || (off && off != 16) || ((feature & 1) && bitmap != 8))
            goto invalid;
    }
    if (!exact(fd, log, PAGE, start))
        return false;
    if (!blank(log))
        *risk = true;
    return true;
invalid:
    m->version = 0;
    return true;
}

/* Stable across an ordinary stop and the narrowly defined reservation delta.
 * Event counters and checksums are still mandatory in the saved witness. */
static bool identity(struct pair *p)
{
    unsigned char key[2 * (8 + 96 + 32 + 4 + 16 + 1)], *out = key;
    for (unsigned i = 0; i < 2; ++i) {
        const struct member *m = p->role[i];
        const unsigned char *sb = m->region + PAGE;
        for (unsigned j = 0; j < 8; ++j)
            *out++ = (unsigned char)(m->sectors >> (8 * j));
        memcpy(out, sb + 4, 96); out += 96;
        memcpy(out, sb + 128, 32); out += 32;
        memcpy(out, sb + 160, 4); out += 4;
        memcpy(out, sb + 168, 16); out += 16;
        *out++ = (unsigned char)m->role;
    }
    return out == key + sizeof(key) && hash(key, sizeof(key), p->token);
}

static void format_uuid(struct pair *p, const unsigned char *uuid)
{
    for (unsigned i = 0; i < 16; ++i) {
        unsigned n = 2 * i + i / 4;
        if (i && !(i % 4))
            p->uuid[n-1] = ':';
        snprintf(p->uuid + n, 3, "%02x", (unsigned)uuid[i]);
    }
}

static enum status classify(struct pair *p, bool risk)
{
    struct member *x = &p->members[0], *y = &p->members[1];
    const unsigned char *a = x->region + PAGE, *b = y->region + PAGE;
    if (x->identified && y->identified && !memcmp(a + 16, b + 16, 16))
        format_uuid(p, a + 16);
    if (risk)
        return RISK;
    if (!x->version || x->version != y->version)
        return UNSUPPORTED;
    if (x->role == y->role || memcmp(a + 16, b + 16, 80) ||
        !memcmp(a + 168, b + 168, 16) || u32(a + 160) == u32(b + 160) ||
        u64(a + 200) != u64(b + 200) || u64(a + 208) != u64(b + 208) ||
        u32(a + 220) != u32(b + 220) ||
        memcmp(a + 256, b + 256, u32(a + 220) * 2))
        return RISK;
    p->role[x->role] = x;
    p->role[y->role] = y;
    if (!identity(p))
        return UNSUPPORTED;
    if (x->reserved != y->reserved)
        return MIXED;
    if (u32(a + 8) != u32(b + 8))
        return UNSUPPORTED;
    if (x->reserved)
        return READY;
    return x->version == 10 && !u32(a + 8) ? LEGACY : UNSUPPORTED;
}

/* Only the fixed 8192-byte region can be offered for backup. No device file
 * descriptor is ever handed to write(). All archive files are create-only. */
static bool archive_file(int dir, const char *name, void *data, size_t size, bool create)
{
    int flags = O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK |
                (create ? O_CREAT | O_EXCL | O_WRONLY : O_RDONLY);
    int fd = openat(dir, name, flags, 0600);
    if (fd < 0)
        return false;
    struct stat st;
    bool ok = !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_nlink == 1 &&
              st.st_uid == geteuid() && (st.st_mode & 07777) == 0600;
    if (ok && create)
        ok = write(fd, data, size) == (ssize_t)size && !fsync(fd);
    else if (ok)
        ok = st.st_size == (off_t)size && exact(fd, data, size, 0);
    return !close(fd) && ok;
}

static bool allowed_delta(const unsigned char *old, const unsigned char *current)
{
    /* Post is already validated as READY 1.0, pre has no log. No event,
     * utime, role, data-size, log payload or unused padding may change. */
    const unsigned char *a = old + PAGE, *b = current + PAGE;
    return zeros(a + 185, 7) && checksum(a, u32(a + 220)) &&
           !memcmp(old, current, PAGE + 186) &&
           !memcmp(a + 192, b + 192, 24) && !memcmp(a + 220, b + 220, PAGE - 220);
}

static bool archive(int dir, const struct pair *p, enum action op)
{
    bool create = op == SAVE;
    char manifest[MANIFEST], disk[MANIFEST];
    unsigned char saved[REGION];
    int n = snprintf(manifest, sizeof(manifest), "BBL1 %s %s\n", p->token, p->uuid);
    if (n <= 0 || (size_t)n >= sizeof(manifest))
        return false;
    for (unsigned i = 0; i < 2; ++i) {
        char hex[65];
        const struct member *m = p->role[i];
        if (m->version != 10 || u32(m->region + PAGE + 8))
            return false;
        if (create && !archive_file(dir, files[i], m->region, REGION, true))
            return false;
        if (!archive_file(dir, files[i], saved, REGION, false) ||
            !zeros(saved + PAGE + 185, 7) || !hash(saved, REGION, hex))
            return false;
        /* Reconciliation is read-only. An unconverted role must still
         * match every archived byte. verify always requires both updates. */
        if (m->reserved) {
            if (create || !allowed_delta(saved, m->region))
                return false;
        } else if (op == VERIFY || memcmp(saved, m->region, REGION)) {
            return false;
        }
        int w = snprintf(manifest + n, sizeof(manifest) - n,
                         "%s %"PRIu64" %"PRIu64" %s\n", files[i], m->sectors, m->super, hex);
        if (w <= 0 || (size_t)w >= sizeof(manifest) - n)
            return false;
        n += w;
    }
    if (create) {
        if (fsync(dir) || !archive_file(dir, "manifest", manifest, n, true) || fsync(dir))
            return false;
        int parent = openat(dir, "..", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        if (parent < 0)
            return false;
        int rc = fsync(parent);
        if (close(parent) || rc)
            return false;
    }
    return archive_file(dir, "manifest", disk, n, false) && !memcmp(disk, manifest, n);
}

static bool backup(const char *path, const struct pair *p, enum action op)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW);
    if (fd < 0)
        return false;
    struct stat st;
    bool ok = !fstat(fd, &st) && st.st_uid == geteuid() &&
              (st.st_mode & 07777) == 0700 && archive(fd, p, op);
    return !close(fd) && ok;
}

static bool take(int fd[2], struct pair *p, enum status *status, bool live)
{
    struct stat st[2];
    bool risk = false;
    for (unsigned i = 0; i < 2; ++i) {
        struct member *m = &p->members[i];
        if (posix_memalign((void **)&m->region, PAGE, REGION) ||
            !geometry(fd[i], &st[i], &m->sectors) || !inspect(fd[i], m, &risk, live))
            return false;
    }
#ifdef BBL_META_FIXTURE
    if (st[0].st_dev == st[1].st_dev && st[0].st_ino == st[1].st_ino)
        return false;
#else
    if (st[0].st_rdev == st[1].st_rdev)
        return false;
#endif
    memset(p->token, '0', 64);
    strcpy(p->uuid, "00000000:00000000:00000000:00000000");
    *status = classify(p, risk);
    return true;
}

static bool same(const struct pair *a, const struct pair *b)
{
    for (unsigned i = 0; i < 2; ++i) {
        const struct member *x = &a->members[i], *y = &b->members[i];
        if (x->version != y->version || x->sectors != y->sectors ||
            memcmp(x->region, y->region, REGION))
            return false;
    }
    return true;
}

int main(int argc, char **argv)
{
    enum action op;
    if (argc != 5)
        return 2;
    if (!strcmp(argv[1], "plan"))
        op = PLAN;
    else if (!strcmp(argv[1], "save"))
        op = SAVE;
    else if (!strcmp(argv[1], "verify"))
        op = VERIFY;
    else if (!strcmp(argv[1], "reconcile"))
        op = RECONCILE;
    else
        return 2;
    umask(077);
    int flags = O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK;
#ifndef BBL_META_FIXTURE
    if (geteuid())
        return 1;
    flags |= O_DIRECT;
    if (op != PLAN)
        flags |= O_EXCL;
#endif
    struct pair p = {0}, q = {0};
    enum status status = UNSUPPORTED, again;
    bool ok = false;
    int fd[2] = {-1,-1};
    for (unsigned i = 0; i < 2; ++i) {
        fd[i] = open(argv[2 + i], flags);
        if (fd[i] < 0 || ((op == VERIFY || op == RECONCILE) && fsync(fd[i])))
            goto out;
    }
    if (!take(fd, &p, &status, op == PLAN) || !take(fd, &q, &again, op == PLAN) ||
        status != again || !same(&p, &q))
        goto out;
    bool permitted = (op == SAVE && status == LEGACY) ||
                     (op == VERIFY && status == READY) ||
                     (op == RECONCILE && (status == LEGACY || status == MIXED || status == READY));
    ok = op == PLAN || (permitted && backup(argv[4], &p, op));
out:
    for (unsigned i = 0; i < 2; ++i) {
        if (fd[i] >= 0 && close(fd[i]))
            ok = false;
        free(p.members[i].region);
        free(q.members[i].region);
    }
    if (!ok) {
        fprintf(stderr, "BBL metadata: refused or incomplete\n");
        return 1;
    }
    if (printf("%s %s %s\n", names[status], p.token, p.uuid) < 0 || fflush(stdout))
        return 1;
    return 0;
}
