/* Host-only. Use the actual parser, catalog and renderer. Substitute only the
 * publication/volume status and NSS in the private publication code. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <time.h>
#include "share-policy.h"
#include "../../package/revival-lan-observer/management-protocol.h"
struct state;
struct private_area;
static bool emit_private(FILE *, const struct state *, bool);
static bool private_report(json_t *, const struct state *);
static int private_plan(struct state *, json_t *, const struct share_policy *, struct private_area **);
#define REVIVAL_PRIVATE_PUBLICATION_H
#define PASSWD "fixture.passwd"
#define main access_entry
#include "revival-access.c"
#undef main
#undef REVIVAL_PRIVATE_PUBLICATION_H

static bool published = true, volume_rw = true, sealed = true;
#define verified_publication() (published ? open("/dev/null", O_RDONLY) : -1)
#define private_volume_available(write) (sealed && (!(write) || volume_rw))
#define private_volume_ready() (sealed && volume_rw)
#define private_area_valid(gid, token) (sealed && private_gid_ok(gid) && strlen(token) == 32)
#include "private-publication.h"
#undef verified_publication
#undef private_volume_available
#undef private_volume_ready
#undef private_area_valid

static char names[32][25], *members[33];
static bool stale;

struct passwd *__wrap_getpwnam(const char *name)
{
    static struct passwd pw = {.pw_gid = 65534, .pw_shell = "/bin/false"};
    for (unsigned i = 0; i < 32; i++)
        if (!strcmp(name, names[i])) {
            pw.pw_uid = 3000 + i;
            return &pw;
        }
    return NULL;
}

struct spwd *__wrap_getspnam(const char *name)
{
    (void)name;
    static struct spwd sp = {.sp_pwdp = "$"};
    return &sp;
}

int __wrap_getgrnam_r(const char *name, struct group *value, char *buffer,
                      size_t size, struct group **result)
{
    unsigned gid;
    assert(sscanf(name, "team%u", &gid) == 1 && strlen(name) < size);
    value->gr_name = strcpy(buffer, name);
    value->gr_gid = stale ? 3100 : gid;
    value->gr_mem = members;
    *result = value;
    return 0;
}

#ifdef PRIVATE_RAID
static char *group_members[2];
static struct group traversal = {.gr_name = "_rvprivate", .gr_gid = PRIVATE_MD_GID, .gr_mem = group_members};

struct group *__wrap_getgrgid(gid_t gid)
{
    assert(gid == 457);
    return &traversal;
}

struct group *__wrap_getgrnam(const char *name)
{
    assert(!strcmp(name, "_rvprivate"));
    return &traversal;
}

static void reserved_group(void)
{
    assert(!private_traversal_identity());
    FILE *users = fopen(PASSWD, "wxe");
    assert(users && fputs("sample:x:3000:65534::/:/bin/false\n", users) >= 0 && !fclose(users));
    assert(private_traversal_identity());
    traversal.gr_name = "other";
    assert(!private_traversal_identity());
    traversal.gr_name = "_rvprivate";
    traversal.gr_gid++;
    assert(!private_traversal_identity());
    traversal.gr_gid = PRIVATE_MD_GID;
    group_members[0] = "sample";
    assert(!private_traversal_identity());
    group_members[0] = NULL;
    users = fopen(PASSWD, "ae");
    assert(users && fputs("application:x:1000:457::/:/bin/false\n", users) >= 0 && !fclose(users));
    assert(!private_traversal_identity() && !unlink(PASSWD));
}
#endif

static void catalog_test(void)
{
    struct private_area area;
    struct private_catalog catalog = {0}, loaded = {0};
    struct share_policy policy = {0};
    json_auto_t *row = json_pack("{s:s,s:i,s:s}", "group", "team3101", "gid", 3101, "mode", "write");
    assert(private_decode(row, false, &area));
    assert(!strcmp(area.entry.name, "Privato-3101") && !private_decode(row, true, &area));
    assert(!json_object_set_new(row, "group", json_string("revival-admin")));
    assert(!private_decode(row, false, &area));
    assert(!json_object_set_new(row, "group", json_string("team3101")));
    assert(!json_object_set_new(row, "directory", json_string("Folder")));
    assert(!private_decode(row, false, &area) && !json_object_del(row, "directory"));
    assert(!json_object_set_new(row, "mode", json_string("unavailable")));
    assert(!private_decode(row, false, &area));
    assert(!json_object_set_new(row, "mode", json_string("write")));
    for (size_t i = 0; i < 2; i++) {
        assert(!json_object_set_new(row, "gid", json_integer(i ? 3356 : 3100)));
        assert(!private_decode(row, false, &area));
    }
    assert(!json_object_set_new(row, "gid", json_integer(3101)));
    assert(!json_object_set_new(row, "token", json_string("bad")));
    assert(!private_decode(row, false, &area) && !private_decode(row, true, &area));
    assert(!json_object_set_new(row, "token", json_string("0123456789abcdef0123456789abcdef")));
    assert(private_decode(row, true, &catalog.areas[0]));
    catalog.count = 1;
    assert(private_names_ok(&catalog, &policy, "data"));
    assert(!private_names_ok(&catalog, &policy, "PRIVATO-3101"));
    policy.count = 1;
    strcpy(policy.shares[0].name, "privato-3101");
    assert(!private_names_ok(&catalog, &policy, "data"));
    int fd = open("catalog", O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    assert(fd >= 0 && !unlink("catalog"));
    assert(!private_load(fd, &loaded));
    assert(private_store(fd, &catalog) && lseek(fd, 0, SEEK_SET) == 0);
    assert(private_load(fd, &loaded) && loaded.count == 1);
    json_auto_t *a = private_record(&catalog), *b = private_record(&loaded);
    assert(json_equal(a, b));
    assert(!json_array_append(a, row));
    char *duplicate = json_dumps(a, JSON_COMPACT);
    assert(duplicate && !ftruncate(fd, 0) && !lseek(fd, 0, SEEK_SET));
    assert(write(fd, duplicate, strlen(duplicate)) == (ssize_t)strlen(duplicate));
    free(duplicate);
    assert(!lseek(fd, 0, SEEK_SET) && !private_load(fd, &loaded));
    assert(!ftruncate(fd, 0) && !lseek(fd, 0, SEEK_SET));
    assert(write(fd, "[]", 2) == 2 && !lseek(fd, 0, SEEK_SET) && !private_load(fd, &loaded));
    assert(private_conflicts(&catalog, &policy, "data") && catalog.areas[0].conflict);
    policy.count = 0;
    assert(!private_conflicts(&catalog, &policy, "data") && !catalog.areas[0].conflict);
    catalog.areas[0].pending = true;
    assert(!ftruncate(fd, 0) && !lseek(fd, 0, SEEK_SET) && private_store(fd, &catalog));
    assert(!lseek(fd, 0, SEEK_SET) && !private_load(fd, &loaded));
    catalog.areas[0].entry.groups[0].permission = SHARE_NONE;
    assert(!ftruncate(fd, 0) && !lseek(fd, 0, SEEK_SET) && private_store(fd, &catalog));
    assert(!lseek(fd, 0, SEEK_SET) && private_load(fd, &loaded) && loaded.areas[0].pending);
    close(fd);
}

static void render(const struct state *state, bool write, const char *mode)
{
    char *buf = NULL;
    size_t size = 0;
    FILE *stream = open_memstream(&buf, &size);
    assert(stream && emit_private(stream, state, write) && !fclose(stream));
    if (!mode) {
        assert(!size);
    } else {
        assert(strstr(buf, "[Privato-3101]") && strstr(buf, PRIVATE_ROOT "/g3101\n"));
        assert(strstr(buf, mode) && strstr(buf, "server smb encrypt = required"));
        assert(strstr(buf, "valid users = user") && !strstr(buf, "revival,") && !strstr(buf, "force user"));
        assert(!strstr(buf, state->private.areas[0].token));
#ifdef PRIVATE_RAID
        assert(strstr(buf, "force group = _rvprivate\n"));
#endif
    }
    free(buf);
}

static json_t *accounts(unsigned count)
{
    assert(count <= 32);
    json_t *record = json_pack("{s:i,s:i,s:[],s:[]}", "version", 2, "generation", 1, "users", "native");
    for (unsigned i = 0; i < count; i++) {
        assert(snprintf(names[i], 25, "user%020u", i) == 24);
        members[i] = names[i];
        json_t *row = json_pack("{s:s,s:i,s:s,s:b}", "name", names[i], "uid", 3000+(int)i,
                                "permission", "groups", "syncing", false);
        assert(!json_array_append_new(json_object_get(record, "native"), row));
    }
    members[count] = NULL;
    assert(valid_record(record));
    return record;
}

static void projection(void)
{
    json_auto_t *record = accounts(32);
    struct state state = {.record = record, .share = "data", .legacy_directory = "."};
    struct share_policy policy = {0};
    json_auto_t *rules = json_array(), *groups = json_array(), *shares = json_array();
    json_auto_t *base = json_pack("{s:i,s:O}", "version", 1, "shares", shares);
    for (int i = 0; i < 16; i++) {
        char group[25];
        if (!i) strcpy(group, "revival-admin");
        else assert(snprintf(group, sizeof(group), "team%020d", 3100+i) == 24);
        assert(!json_array_append_new(rules, json_pack("{s:s,s:i,s:s}", "name", group, "gid", 3100+i,
                                                     "permission", "write")));
        assert(!json_array_append_new(groups, json_pack("{s:s,s:i}", "name", group, "gid", 3100+i)));
        if (i && i <= PRIVATE_LIMIT) {
            char before[65], after[65];
            struct private_area *created = NULL;
            json_auto_t *change = json_pack("{s:s,s:i,s:s}", "group", group, "gid", 3100+i, "mode", "write");
            assert(shares_revision(&state, base, before));
            assert(private_plan(&state, change, &policy, &created) == OK && created);
            assert(snprintf(created->token, sizeof(created->token), "%032x", i) == 32);
            assert(shares_revision(&state, base, after) && strcmp(before, after));
        }
    }
    assert(state.private.count == PRIVATE_LIMIT);
    struct private_area *rejected = NULL;
    json_auto_t *extra = json_pack("{s:s,s:i,s:s}", "group", "team3107", "gid", 3107, "mode", "read");
    int stream = memfd_create("reply", MFD_CLOEXEC), saved = dup(STDOUT_FILENO);
    assert(saved >= 0 && stream >= 0 && dup2(stream, STDOUT_FILENO) >= 0);
    assert(private_plan(&state, extra, &policy, &rejected) == CONFLICT);
    assert(!fflush(stdout) && dup2(saved, STDOUT_FILENO) >= 0 && !lseek(stream, 0, SEEK_SET));
    json_auto_t *failure = json_loadfd(stream, 0, NULL);
    assert(!strcmp(field(failure, "error"), "private_area_limit"));
    assert(!rejected && state.private.count == PRIVATE_LIMIT);
    close(stream);
    close(saved);
    render(&state, true, "read only = no");
    render(&state, false, "read only = yes");
    volume_rw = false;
    render(&state, true, "read only = yes");
    volume_rw = true;
    sealed = false;
    render(&state, true, NULL);
    sealed = true;
    stale = true;
    render(&state, true, NULL);
    stale = false;
    members[0] = NULL;
    render(&state, true, NULL);
    members[0] = names[0];

    for (int i = 0; i < 16; i++) {
        char dir[256], name[33];
        assert(snprintf(name, sizeof(name), "S%031d", i) == 32);
        assert(snprintf(dir, sizeof(dir), "d%0254d", i) == 255);
        assert(!json_array_append_new(shares, json_pack("{s:s,s:s,s:O,s:s}", "name", name,
            "directory", dir, "groups", rules, "encryption", "if_required")));
    }
    assert(!json_object_set_new(base, "version", json_integer(2)));
    assert(!json_object_set(base, "primary_groups", rules));
    assert(!json_object_set_new(base, "primary_encryption", json_string("if_required")));
    assert(share_policy_parse(base, "data", &policy));
    char rev[65];
    assert(shares_revision(&state, base, rev));
    json_auto_t *reply = json_pack("{s:s,s:O,s:O,s:s}", "revision", rev, "shares", shares,
                                     "primary_groups", rules, "primary_encryption", "if_required");
    size_t body = json_dumpb(reply, NULL, 0, JSON_COMPACT);
    assert(body && body <= MANAGEMENT_SHARE_PERMISSIONS_BODY);
    assert(!json_object_del(reply, "primary_encryption"));
    assert(!json_object_set_new(reply, "legacy", json_pack("{s:s,s:s,s:s}",
           "name", "data", "directory", ".", "encryption", "if_required")));
    assert(!json_object_set(reply, "groups", groups));
    assert(!json_object_set_new(reply, "access_revision", json_string(rev)));
    assert(!json_object_set_new(reply, "mount", json_string("read-write")));
    assert(!json_object_set_new(reply, "samba", json_string("read-write")));
    assert(!json_object_set_new(reply, "writable", json_true()));
    assert(!json_object_set_new(reply, "nfs", json_pack("{s:s,s:s,s:s}", "active", "read-write",
        "read_client", "CLIENT-ADDR-001", "write_client", "CLIENT-ADDR-002")));
    assert(private_report(reply, &state));
    json_t *areas = json_object_get(reply, "private_areas");
    assert(json_array_size(areas) == PRIVATE_LIMIT);
    for (size_t i = 0; i < PRIVATE_LIMIT; i++) {
        json_t *row = json_array_get(areas, i);
        assert(!json_object_get(row, "token") && json_array_size(json_object_get(row, "members")) == 32);
    }
    size_t size = json_dumpb(reply, NULL, 0, JSON_COMPACT) + 1;
    printf("Shares body %zu/%u, reply %zu/%u bytes\n", body,
           (unsigned)MANAGEMENT_SHARE_PERMISSIONS_BODY, size,
           management_reply_limit(MANAGEMENT_SHARE_PERMISSIONS_GET));
    fflush(stdout);
    assert(size > 1 && size <= management_reply_limit(MANAGEMENT_SHARE_PERMISSIONS_GET));
    assert(size <= management_reply_limit(MANAGEMENT_SHARE_PERMISSIONS_SAVE));
    published = false;
    assert(private_report(reply, &state));
    json_t *row = json_array_get(json_object_get(reply, "private_areas"), 0);
    assert(!json_array_size(json_object_get(row, "members")) && json_is_false(json_object_get(row, "available")));
    json_auto_t *off = json_pack("{s:s,s:i,s:s}", "group", state.private.areas[0].entry.groups[0].name,
                                  "gid", 3101, "mode", "off");
    struct private_area *created = NULL;
    assert(private_plan(&state, off, &policy, &created) == OK && !created);
    assert(!strcmp(private_mode(&state.private.areas[0]), "off"));
    assert(!strcmp(state.private.areas[0].token, "00000000000000000000000000000001"));
    published = true;
    assert(private_report(reply, &state));
    row = json_array_get(json_object_get(reply, "private_areas"), 0);
    assert(json_is_true(json_object_get(row, "available")));
    assert(!json_array_size(json_object_get(row, "members")));
}

/* Optional cost of the private fragment only. Same publication/volume/NSS
 * fixtures as above. VmHWM describes the whole host process, including
 * setup, libraries and allocator, not the live bytes owned by this code. */
static size_t fragment(const struct state *state, bool config)
{
    char *text = NULL;
    size_t size = 0;
    if (config) {
        FILE *out = open_memstream(&text, &size);
        assert(out && emit_private(out, state, true) && !fclose(out));
    } else {
        json_auto_t *value = json_object();
        assert(value && private_report(value, state));
        text = json_dumps(value, JSON_COMPACT);
        assert(text);
        size = strlen(text);
    }
    free(text);
    return size;
}

static long high_water_kib(void)
{
    FILE *status = fopen("/proc/self/status", "re");
    char line[256];
    long kib = -1;
    assert(status);
    while (fgets(line, sizeof(line), status)) {
        if (sscanf(line, "VmHWM: %ld kB", &kib) == 1) break;
    }
    assert(!fclose(status) && kib > 0);
    return kib;
}

static unsigned long long cpu_ns(void)
{
    struct timespec stamp;
    assert(!clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &stamp));
    return 1000000000ULL * stamp.tv_sec + stamp.tv_nsec;
}

static void cost(bool config, unsigned count)
{
    assert(!count || count == 1 || count == PRIVATE_LIMIT);
    unsigned users = count == PRIVATE_LIMIT ? 32 : 1;
    json_auto_t *record = accounts(users);
    struct state state = {.record = record, .share = "data", .legacy_directory = "."};
    for (unsigned i = 0; i < count; ++i) {
        char group[25];
        assert(snprintf(group, sizeof(group), "team%020u", 3101+i) == 24);
        json_auto_t *row = json_pack("{s:s,s:i,s:s,s:s}", "group", group, "gid", 3101+(int)i,
                                     "mode", "write", "token", "0123456789abcdef0123456789abcdef");
        assert(private_decode(row, true, &state.private.areas[i]));
    }
    state.private.count = count;
    enum { REPEATS = 5, ITERATIONS = 100 };
    unsigned long long totals[REPEATS];
    long before = high_water_kib();
    size_t bytes = fragment(&state, config);
    for (int r = 0; r < REPEATS; ++r) {
        unsigned long long begin = cpu_ns();
        for (int i = 0; i < ITERATIONS; ++i)
            assert(fragment(&state, config) == bytes);
        totals[r] = cpu_ns() - begin;
    }
    long after = high_water_kib();
    for (int r = 0; r < REPEATS; ++r)
        printf("%s\t%u\t%u\t%zu\t%ld\t%ld\t%d\t%d\t%llu\n", config ? "config" : "json",
               count, users, bytes, before, after, r+1, ITERATIONS, totals[r]);
}

int main(int argc, char **argv)
{
    if (argc == 3 && (!strcmp(argv[1], "config") || !strcmp(argv[1], "json"))) {
        cost(!strcmp(argv[1], "config"), (unsigned)strtoul(argv[2], NULL, 10));
        return 0;
    }
    assert(argc == 1);
#ifdef PRIVATE_RAID
    reserved_group();
#endif
    catalog_test();
    projection();
    puts("PASS private catalog, fixed binding, service rendering and API projection");
}
