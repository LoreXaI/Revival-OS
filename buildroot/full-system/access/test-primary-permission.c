/* Host-only. Exercise the renderer and access response with isolated NSS. */
#define main access_entry
#include "revival-access.c"
#undef main
#include "../../package/revival-lan-observer/config-protocol.h"
#include <assert.h>

static bool locked, wrong_uid, missing_group;
static unsigned editor_gid = 3355;

struct passwd *__wrap_getpwnam(const char *name)
{
    static struct passwd pw = {.pw_gid = 65534, .pw_shell = "/bin/false"};
    if (!strcmp(name, "reader")) pw.pw_uid = 3000;
    else if (!strcmp(name, "editor")) pw.pw_uid = wrong_uid ? 3004 : 3001;
    else if (!strcmp(name, "outside")) pw.pw_uid = 3002;
    else if (!strcmp(name, "legacy")) pw.pw_uid = 2000;
    else {
        unsigned uid;
        assert(sscanf(name, "fixture%u", &uid) == 1);
        pw.pw_uid = uid;
    }
    return &pw;
}

struct spwd *__wrap_getspnam(const char *name)
{
    static struct spwd sp;
    sp.sp_pwdp = locked && !strcmp(name, "editor") ? "!" : "$";
    return &sp;
}

int __wrap_getgrnam_r(const char *name, struct group *value, char *buffer,
                      size_t size, struct group **result)
{
    static char *readers[] = {"reader", "editor", NULL};
    static char *editors[] = {"editor", NULL};
    assert(size > strlen(name));
    *result = NULL;
    if (!strcmp(name, "readers")) {
        value->gr_gid = 3101;
        value->gr_mem = readers;
    } else {
        assert(!strcmp(name, "editors"));
        if (missing_group)
            return 0;
        value->gr_gid = editor_gid;
        value->gr_mem = editors;
    }
    value->gr_name = strcpy(buffer, name);
    *result = value;
    return 0;
}

int __wrap_getgrouplist(const char *name, gid_t group, gid_t *groups, int *count)
{
    (void)name;
    assert(*count > 0);
    groups[0] = group;
    *count = 1;
    return 1;
}

struct group *__wrap_getgrgid(gid_t gid)
{
    static struct group group = {.gr_name = "nogroup"};
    assert(gid == 65534);
    return &group;
}

static void expect(struct state *state, const struct share_policy *policy,
                   bool published, bool writable, const char *legacy,
                   const char *reader, const char *editor, const char *outside)
{
    json_auto_t *candidates = json_array();
    json_auto_t *before = json_deep_copy(state->record);
    json_auto_t *reply = access_report(state, policy, candidates, published, writable);
    assert(reply && json_equal(before, state->record));
    assert(json_is_true(json_object_get(reply, "primary_by_group")) == policy->primary_by_group);
    assert(json_is_true(json_object_get(reply, "writable")) == writable);
    json_t *users = json_object_get(reply, "users");
    const char *expected[] = {legacy, reader, editor, outside};
    const char *saved[] = {"write", "write", "groups", "read"};
    assert(json_array_size(users) == 4);
    for (size_t i = 0; i < 4; i++) {
        json_t *user = json_array_get(users, i);
        assert(!strcmp(field(user, "primary_permission"), expected[i]));
        assert(!strcmp(field(user, "permission"), saved[i]));
    }
    json_t *entry = json_array_get(users, 2);
    assert(json_is_true(json_object_get(entry, "linked")));
    assert(json_is_true(json_object_get(entry, "syncing")) ==
           (wrong_uid || syncing(json_array_get(json_object_get(state->record, "native"), 1))));
}

static void rendered(struct state *state, const struct share_policy *policy, bool writable, const char *expected)
{
    char *text = NULL;
    size_t size = 0;
    FILE *f = open_memstream(&text, &size);
    assert(f);
    emit_group_users(f, json_object_get(state->record, "native"), &policy->primary, writable);
    assert(fclose(f) == 0 && !strcmp(text, expected));
    free(text);
}

static void projection(void)
{
    json_auto_t *record = json_loads(
        "{\"version\":2,\"generation\":1,\"users\":["
        "{\"name\":\"legacy\",\"uid\":2000,\"permission\":\"write\"}],\"native\":["
        "{\"name\":\"reader\",\"uid\":3000,\"permission\":\"write\",\"syncing\":false},"
        "{\"name\":\"editor\",\"uid\":3001,\"permission\":\"groups\",\"syncing\":false},"
        "{\"name\":\"outside\",\"uid\":3002,\"permission\":\"read\",\"syncing\":false}]}", 0, NULL);
    assert(valid_record(record));
    struct state state = {.record = record, .share = "data"};
    struct share_policy policy = {0};
    expect(&state, &policy, true, true, "write", "write", "none", "read");
    expect(&state, &policy, true, false, "read", "read", "none", "read");
    expect(&state, &policy, false, true, "write", "unavailable", "unavailable", "unavailable");
    json_auto_t *settings = json_loads(
        "{\"version\":2,\"primary_groups\":["
        "{\"name\":\"readers\",\"gid\":3101,\"permission\":\"read\"},"
        "{\"name\":\"editors\",\"gid\":3355,\"permission\":\"write\"}],"
        "\"shares\":[{\"name\":\"Work\",\"directory\":\"Folder\",\"groups\":[]}]}", 0, NULL);
    assert(share_policy_parse(settings, "data", &policy));
    expect(&state, &policy, true, true, "none", "read", "write", "none");
    rendered(&state, &policy, true, "\n    valid users = revival, reader, editor\n    read list = reader\n");
    expect(&state, &policy, true, false, "none", "read", "read", "none");
    rendered(&state, &policy, false, "\n    valid users = revival, reader, editor\n");
    expect(&state, &policy, false, true, "none", "unavailable", "unavailable", "unavailable");
    editor_gid = 3102;
    expect(&state, &policy, true, true, "none", "read", "read", "none");
    editor_gid = 3355;
    missing_group = true;
    expect(&state, &policy, true, true, "none", "read", "read", "none");
    missing_group = false;
    locked = true;
    expect(&state, &policy, true, true, "none", "read", "unavailable", "none");
    rendered(&state, &policy, true, "\n    valid users = revival, reader\n    read list = reader\n");
    locked = false;
    wrong_uid = true;
    expect(&state, &policy, true, true, "none", "read", "unavailable", "none");
    wrong_uid = false;
    json_t *editor = json_array_get(json_object_get(record, "native"), 1);
    assert(!json_object_set_new(editor, "syncing", json_true()));
    expect(&state, &policy, true, true, "none", "read", "unavailable", "none");
    assert(!json_object_set_new(editor, "syncing", json_false()));
    policy.primary.group_count = 0;
    expect(&state, &policy, true, true, "none", "none", "none", "none");
    rendered(&state, &policy, true, "\n    valid users = revival\n");
}

static void capacity(void)
{
    json_auto_t *record = json_pack("{s:i,s:i,s:[],s:[]}", "version", 2, "generation", 1, "users", "native");
    for (unsigned list = 0; list < 2; list++) {
        json_t *array = json_object_get(record, list ? "native" : "users");
        unsigned count = list ? MAX_NATIVE_UID - MIN_NATIVE_UID + 1 : MAX_USERS;
        for (unsigned i = 0; i < count; i++) {
            char name[25];
            unsigned uid = i + (list ? MIN_NATIVE_UID : FIRST_UID);
            assert(snprintf(name, sizeof(name), "fixture%017u", uid) == 24);
            json_t *item = json_pack("{s:s,s:i,s:s}", "name", name, "uid", (int)uid, "permission", list ? "groups" : "write");
            if (list) assert(!json_object_set_new(item, "syncing", json_false()));
            assert(!json_array_append_new(array, item));
        }
    }
    assert(valid_record(record));
    struct state state = {.record = record};
    memset(state.revision, 'a', 64);
    memset(state.share, 's', 32);
    struct share_policy policy = {0};
    json_auto_t *candidates = json_array();
    json_auto_t *reply = access_report(&state, &policy, candidates, false, false);
    assert(reply);
    size_t bytes = json_dumpb(reply, NULL, 0, JSON_COMPACT) + 1;
    printf("Access response, 16 SMB-only + 32 linked, single legacy GID: %zu/%d bytes\n", bytes, CONFIG_MAX_REPLY);
    assert(bytes > 1 && bytes <= CONFIG_MAX_REPLY);
}

int main(void)
{
    projection();
    capacity();
    puts("PASS Samba primary policy, group renderer, read-only cap, unavailable identities and response budget");
}
