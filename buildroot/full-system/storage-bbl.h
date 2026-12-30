/* RAID1, two roles. Passive MD sysfs view, in 512-byte logical sectors.
 * An empty list cannot distinguish disabled logging from an unused log. */
#ifndef REVIVAL_STORAGE_BBL_H
#define REVIVAL_STORAGE_BBL_H

#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define BBL_JSON_SIZE 384
#define BBL_WRITE_ERROR 1u
#define BBL_WANT_REPLACEMENT 2u

enum bbl_status { BBL_UNKNOWN, BBL_CLEAR, BBL_RISK, BBL_OVERLAP };
typedef unsigned long long bbl_sector;
struct bbl_result {
    enum bbl_status status;
    unsigned affected, unknown, flags[2];
    bbl_sector sectors[2], pending[2], overlap;
};

static inline const char *bbl_name(enum bbl_status status)
{
    switch (status) {
    case BBL_CLEAR: return "clear";
    case BBL_RISK: return "risk";
    case BBL_OVERLAP: return "overlap";
    default: return "unknown";
    }
}

static inline bool bbl_json(const struct bbl_result *r, char *buf, size_t size)
{
    int n = snprintf(buf, size,
        "{\"status\":\"%s\",\"affected\":%u,\"unknown\":%u,"
        "\"sectors\":[%llu,%llu],\"pending\":[%llu,%llu],"
        "\"flags\":[%u,%u],\"overlap\":%llu}",
        bbl_name(r->status), r->affected, r->unknown,
        r->sectors[0], r->sectors[1], r->pending[0], r->pending[1],
        r->flags[0], r->flags[1], r->overlap);
    return n >= 0 && (size_t)n < size;
}

/* badblocks_show() is a single sysfs page (4 KiB on Kirkwood). The last
 * line may be truncated even when userspace has reached EOF. */
static inline bool bbl_read(int dir, const char *name, char *s, size_t cap)
{
    struct stat st;
    int fd = openat(dir, name, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return false;
    bool ok = !fstat(fd, &st) && S_ISREG(st.st_mode);
    size_t n = 0;
    while (ok && n < cap) {
        ssize_t got = read(fd, s+n, cap-n);
        if (!got) break;
        if (got < 0) { ok = false; break; }
        n += (size_t)got;
    }
    close(fd);
    if (!ok || n >= cap-1 || memchr(s, 0, n) || (n && s[n-1] != '\n')) {
        s[0] = 0;
        return false;
    }
    s[n] = 0;
    return true;
}

static inline bool bbl_eq(int dir, const char *name, const char *expected)
{
    char s[256];
    return bbl_read(dir, name, s, sizeof(s)) && !strcmp(s, expected);
}

struct bbl_span { bbl_sector start, end; };
struct bbl_map { struct bbl_span *spans; size_t n; };

static inline int bbl_order(const void *a, const void *b)
{
    const struct bbl_span *x = a, *y = b;
    return (x->start > y->start) - (x->start < y->start);
}

static inline bbl_sector bbl_union(struct bbl_span *spans, size_t *count)
{
    if (!*count) return 0;
    qsort(spans, *count, sizeof(*spans), bbl_order);
    size_t k = 0;
    bbl_sector sectors = 0;
    for (size_t i = 1; i < *count; i++) {
        if (spans[i].start > spans[k].end) {
            sectors += spans[k].end - spans[k].start;
            spans[++k] = spans[i];
        } else if (spans[i].end > spans[k].end) {
            spans[k].end = spans[i].end;
        }
    }
    *count = k+1;
    return sectors + (spans[k].end - spans[k].start);
}

static inline bool bbl_number(const char **s, char delim, bbl_sector *out)
{
    bbl_sector v = 0;
    if (**s < '0' || **s > '9') return false;
    do {
        unsigned digit = (unsigned)(*(*s)++ - '0');
        if (v > (ULLONG_MAX-digit)/10) return false;
        v = v*10 + digit;
    } while (**s >= '0' && **s <= '9');
    *out = v;
    return *(*s)++ == delim;
}

static inline bool bbl_list(int dir, const char *name, struct bbl_map *m, bbl_sector *count)
{
    char buf[4096];
    if (!bbl_read(dir, name, buf, sizeof(buf))) return false;
    if (!*buf) return true;
    /* At most one interval per four bytes. No allocation for empty lists. */
    m->spans = malloc((strlen(buf)/4 + 1) * sizeof(*m->spans));
    if (!m->spans) return false;
    const char *s = buf;
    bool ok = true;
    while (*s) {
        bbl_sector start, len;
        if (!bbl_number(&s, ' ', &start) || !bbl_number(&s, '\n', &len) ||
            !len || len > ULLONG_MAX-start) {
            ok = false;
            break;
        }
        m->spans[m->n++] = (struct bbl_span){start, start+len};
    }
    *count = bbl_union(m->spans, &m->n);
    return ok;
}

static inline bbl_sector bbl_intersection(struct bbl_map a, struct bbl_map b)
{
    bbl_sector n = 0;
    size_t i = 0, j = 0;
    while (i < a.n && j < b.n) {
        struct bbl_span x = a.spans[i], y = b.spans[j];
        bbl_sector start = x.start > y.start ? x.start : y.start;
        bbl_sector end = x.end < y.end ? x.end : y.end;
        if (end > start) n += end-start;
        if (x.end <= y.end) i++;
        if (y.end <= x.end) j++;
    }
    return n;
}

static inline bool bbl_state(const char *state, unsigned *flags, bool pending)
{
    bool sync = false, ok = true;
    while (*state) {
        size_t n = strcspn(state, ",\n");
        if (n == 7 && !memcmp(state,"in_sync",n) && !sync) sync = true;
        else if (n == 11 && !memcmp(state,"write_error",n)) *flags |= BBL_WRITE_ERROR;
        else if (n == 16 && !memcmp(state,"want_replacement",n)) *flags |= BBL_WANT_REPLACEMENT;
        /* MD state_show() may add faulty and blocked while unacked
         * sectors are present. Those labels do not change their LBAs.
         * Still require in_sync and a stable pending subset for overlap. */
        else if (!(pending && ((n == 6 && !memcmp(state,"faulty",n)) ||
                              (n == 7 && !memcmp(state,"blocked",n))))) ok = false;
        state += n;
        if (*state != ',') return ok && sync && !strcmp(state, "\n");
        state++;
    }
    return false;
}

static inline bool bbl_same(const struct stat *a, const struct stat *b)
{
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino;
}

static inline bool bbl_scalar(int dir, const char *name, bbl_sector *value)
{
    char buf[32];
    const char *s = buf;
    return bbl_read(dir,name,buf,sizeof(buf)) && bbl_number(&s, '\n', value) && !*s;
}

struct bbl_view {
    struct bbl_map all, pending;
    bbl_sector sectors, unacked;
};

static inline bool bbl_load(int fd, struct bbl_view *v)
{
    bool ok = bbl_list(fd, "bad_blocks", &v->all, &v->sectors);
    if (!bbl_list(fd, "unacknowledged_bad_blocks", &v->pending, &v->unacked)) ok = false;
    /* unacknowledged_bad_blocks is a subset, never add its count. */
    return ok && bbl_intersection(v->all, v->pending) == v->unacked;
}

static inline void bbl_free(struct bbl_view *v)
{
    free(v->all.spans);
    free(v->pending.spans);
}

static inline bool bbl_equal(struct bbl_map a, struct bbl_map b)
{
    if (a.n != b.n) return false;
    for (size_t i = 0; i < a.n; i++)
        if (a.spans[i].start != b.spans[i].start || a.spans[i].end != b.spans[i].end)
            return false;
    return true;
}

/* Linux rdev_set_badblocks() records sectors including data_offset.
 * Translate only when the two affected members need to be compared. */
static inline bool bbl_geometry(int dir, int fd[2], bbl_sector *size, bbl_sector offset[2])
{
    if (!bbl_eq(dir,"reshape_position","none\n") ||
        !bbl_scalar(dir,"component_size",size) || !*size || *size > ULLONG_MAX/2) return false;
    *size *= 2;  /* KiB to 512-byte sectors */
    for (int i = 0; i < 2; i++)
        if (!bbl_scalar(fd[i],"offset",&offset[i]) || offset[i] > ULLONG_MAX-*size)
            return false;
    return true;
}

static inline bool bbl_translate(struct bbl_map map, bbl_sector size, bbl_sector offset)
{
    for (size_t j = 0; j < map.n; j++) {
        struct bbl_span *p = map.spans+j;
        if (p->start < offset || p->end > offset+size) return false;
        p->start -= offset;
        p->end -= offset;
    }
    return true;
}

/* Revalidate both identities and list contents. A sample is not a
 * reservation. Callers hold their normal locks across checks and actions. */
static inline struct bbl_result bbl_scan(const char *md)
{
    struct bbl_result r = { .status = BBL_UNKNOWN, .unknown = 3 };
    int dir = open(md, O_DIRECTORY | O_RDONLY | O_CLOEXEC);
    if (dir < 0) return r;
    struct stat array, check;
    if (fstat(dir, &array) || !bbl_eq(dir,"level","raid1\n") ||
        !bbl_eq(dir,"raid_disks","2\n")) {
        close(dir);
        return r;
    }
    const char *rd[] = {"rd0", "rd1"}, *slot[] = {"0\n", "1\n"};
    int fd[2];
    struct bbl_view view[2] = {0};
    struct stat member[2], block[2];
    bool identity[2] = {false,false};
    char state[2][256] = {{0}};
    for (int i = 0; i < 2; i++) {
        fd[i] = openat(dir, rd[i], O_DIRECTORY | O_RDONLY | O_CLOEXEC);
        if (fd[i] < 0) continue;
        identity[i] = !fstat(fd[i], &member[i]) &&
            !fstatat(fd[i], "block", &block[i], 0) && S_ISDIR(block[i].st_mode) &&
            bbl_eq(fd[i],"slot",slot[i]);
        bool ok = bbl_read(fd[i], "state", state[i], sizeof(state[i]));
        if (!bbl_load(fd[i], &view[i])) ok = false;
        if (!bbl_state(state[i], &r.flags[i], view[i].unacked != 0)) ok = false;
        if (ok && identity[i]) r.unknown &= ~(1u << i);
    }
    if (identity[0] && identity[1] && bbl_same(&block[0], &block[1]))
        r.unknown = 3;
    bbl_sector size = 0, offset[2] = {0}, size2, offset2[2];
    bool both = view[0].sectors && view[1].sectors;
    if (both && !bbl_geometry(dir,fd,&size,offset)) r.unknown = 3;
    for (int i = 0; i < 2; i++) {
        if (fd[i] < 0) continue;
        struct bbl_view v = {0};
        char s[256];
        if (!bbl_load(fd[i], &v) || !bbl_equal(v.all, view[i].all) ||
            !bbl_equal(v.pending, view[i].pending)) r.unknown |= 1u << i;
        if (!bbl_read(fd[i], "state", s, sizeof(s)) ||
            !bbl_state(s, &r.flags[i], v.unacked != 0) || strcmp(state[i], s)) r.unknown |= 1u << i;
        if (!identity[i] || fstatat(dir, rd[i], &check, 0) || !bbl_same(&member[i], &check) ||
            fstatat(fd[i], "block", &check, 0) || !bbl_same(&block[i], &check) ||
            !bbl_eq(fd[i],"slot",slot[i])) r.unknown |= 1u << i;
        /* During a change retain the larger observed counts as evidence,
         * never infer concurrent overlap from incompatible snapshots. */
        r.sectors[i] = v.sectors > view[i].sectors ? v.sectors : view[i].sectors;
        r.pending[i] = v.unacked > view[i].unacked ? v.unacked : view[i].unacked;
        if (r.sectors[i] || r.pending[i] || r.flags[i]) r.affected |= 1u << i;
        bbl_free(&v);
    }
    if (stat(md, &check) || !bbl_same(&array, &check) ||
        !bbl_eq(dir,"level","raid1\n") || !bbl_eq(dir,"raid_disks","2\n"))
        r.unknown = 3;
    if (both && !r.unknown) {
        if (!bbl_geometry(dir,fd,&size2,offset2) || size != size2 ||
            offset[0] != offset2[0] || offset[1] != offset2[1]) r.unknown = 3;
        for (int i = 0; i < 2; i++)
            if (!bbl_translate(view[i].all,size,offset[i])) r.unknown |= 1u << i;
        if (!r.unknown) r.overlap = bbl_intersection(view[0].all, view[1].all);
    }
    for (int i = 0; i < 2; i++) {
        if (fd[i] >= 0) close(fd[i]);
        bbl_free(&view[i]);
    }
    close(dir);
    r.status = r.overlap ? BBL_OVERLAP : r.affected ? BBL_RISK :
               r.unknown ? BBL_UNKNOWN : BBL_CLEAR;
    return r;
}
#endif
