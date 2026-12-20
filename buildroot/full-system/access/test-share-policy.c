#define _POSIX_C_SOURCE 200809L
#include "share-policy.h"

#include <assert.h>
#include <errno.h>
#include <grp.h>
#include <stdio.h>
#include <string.h>

static char *readers[] = {"alice", "carol", NULL};
static char *writers[] = {"bob", "carol", NULL};
static gid_t writers_gid = 3102;
static bool readers_present = true;
static bool writers_lookup_error = false;

int __wrap_getgrnam_r(const char *name, struct group *value, char *buffer,
                      size_t size, struct group **result)
{
    assert(size > strlen(name));
    *result = NULL;
    if (!strcmp(name, "editors") && writers_lookup_error)
        return EIO;
    if (!strcmp(name, "readers") && readers_present) {
        value->gr_gid = 3101;
        value->gr_mem = readers;
    } else if (!strcmp(name, "editors")) {
        value->gr_gid = writers_gid;
        value->gr_mem = writers;
    } else {
        return 0;
    }
    value->gr_name = strcpy(buffer, name);
    *result = value;
    return 0;
}

static json_t *record(const char *rows)
{
    json_error_t error;
    json_t *shares = json_loads(rows, JSON_REJECT_DUPLICATES | JSON_ALLOW_NUL, &error);
    assert(shares);
    json_t *value = json_pack("{s:i,s:o}", "version", 1, "shares", shares);
    assert(value);
    return value;
}

static void check_invalid(const char *rows)
{
    struct share_policy policy;
    json_t *value = record(rows);
    assert(!share_policy_parse(value, "data", &policy));
    assert(!policy.count);
    json_decref(value);
}

static void test_grants(void)
{
    struct share_policy policy;
    json_t *value = record("["
                           "{\"name\":\"Photos\",\"directory\":\"Family Photos\",\"groups\":["
                           "{\"name\":\"readers\",\"gid\":3101,\"permission\":\"read\"},"
                           "{\"name\":\"editors\",\"gid\":3102,\"permission\":\"write\"}]},"
                           "{\"name\":\"Private\",\"directory\":\"Private\",\"groups\":[]}]");
    assert(share_policy_parse(value, "data", &policy));
    json_decref(value);
    assert(policy.count == 2);
    const struct share_entry *photos = share_policy_find(&policy, "PHOTOS");
    assert(photos && !strcmp(photos->directory, "Family Photos") && photos->group_count == 2);
    const struct share_entry *private = share_policy_find(&policy, "Private");
    assert(private && private->group_count == 0);
    assert(!share_policy_find(&policy, "data"));
    assert(share_policy_groups_current(&policy, NULL));
    assert(share_policy_permission(photos, "alice") == SHARE_READ);
    assert(share_policy_permission(photos, "bob") == SHARE_WRITE);
    assert(share_policy_permission(photos, "carol") == SHARE_WRITE);
    assert(share_policy_permission(photos, "dave") == SHARE_NONE);
    assert(share_policy_permission(private, "carol") == SHARE_NONE);

    writers[0] = "dave";
    assert(share_policy_permission(photos, "bob") == SHARE_NONE);
    assert(share_policy_permission(photos, "dave") == SHARE_WRITE);
    writers_gid = 3103;
    assert(!share_policy_groups_current(&policy, NULL));
    assert(share_policy_groups_current(&policy, &policy));
    assert(share_policy_permission(photos, "dave") == SHARE_NONE);
    assert(share_policy_permission(photos, "carol") == SHARE_READ);
    writers_gid = 3102;
    readers_present = false;
    assert(!share_policy_groups_current(&policy, NULL));
    assert(share_policy_permission(photos, "alice") == SHARE_NONE);
    assert(share_policy_permission(photos, "carol") == SHARE_WRITE);
    readers_present = true;
    writers_lookup_error = true;
    assert(!share_policy_groups_current(&policy, NULL));
    assert(share_policy_permission(photos, "carol") == SHARE_READ);
    writers_lookup_error = false;
}

static void test_invalid_policy(void)
{
    static const char *const invalid[] = {
        "[{\"name\":\"DATA\",\"directory\":\"Photos\",\"groups\":[]}]",
        "[{\"name\":\"gLoBaL\",\"directory\":\"Photos\",\"groups\":[]}]",
        "[{\"name\":\"homes\",\"directory\":\"Photos\",\"groups\":[]}]",
        "[{\"name\":\"ipc$\",\"directory\":\"Photos\",\"groups\":[]}]",
        "[{\"name\":\"Photos]\",\"directory\":\"Photos\",\"groups\":[]}]",
        "[{\"name\":\"Photos\",\"directory\":\"..\",\"groups\":[]}]",
        "[{\"name\":\"Photos\",\"directory\":\"parent/../Photos\",\"groups\":[]}]",
        "[{\"name\":\"Photos\",\"directory\":\"/parent/Photos\",\"groups\":[]}]",
        "[{\"name\":\"Photos\",\"directory\":\"parent//Photos\",\"groups\":[]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\\u0000more\",\"groups\":[]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos \",\"groups\":[]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":{}}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":[],\"path\":\"/mnt\"}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":[]},"
        "{\"name\":\"photos\",\"directory\":\"Camera\",\"groups\":[]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":[]},"
        "{\"name\":\"Camera\",\"directory\":\"photos\",\"groups\":[]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":["
        "{\"name\":\"readers\",\"gid\":3101,\"permission\":\"delete\"}]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":["
        "{\"name\":\"readers\",\"gid\":\"3101\",\"permission\":\"write\"}]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":["
        "{\"name\":\"root\",\"gid\":3101,\"permission\":\"write\"}]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":["
        "{\"name\":\"readers\",\"gid\":3100,\"permission\":\"write\"}]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":["
        "{\"name\":\"readers\",\"gid\":3101,\"permission\":\"write\"},"
        "{\"name\":\"readers\",\"gid\":3102,\"permission\":\"read\"}]}]",
        "[{\"name\":\"Photos\",\"directory\":\"Photos\",\"groups\":["
        "{\"name\":\"readers\",\"gid\":3101,\"permission\":\"write\"},"
        "{\"name\":\"editors\",\"gid\":3101,\"permission\":\"read\"}]}]",
    };
    for (size_t index = 0; index < sizeof(invalid) / sizeof(*invalid); index++)
        check_invalid(invalid[index]);
}

static json_t *make_share(unsigned index, json_t *rules)
{
    char name[16];
    snprintf(name, sizeof(name), "share%u", index);
    return json_pack("{s:s,s:s,s:o}", "name", name, "directory", name, "groups", rules);
}

static void test_limits(void)
{
    struct share_policy policy;
    json_t *value = record("[]");
    assert(share_policy_parse(value, "data", &policy) && !policy.count);
    assert(!policy.primary_by_group);
    assert(share_policy_state_format(&policy) == 1);
    assert(share_policy_directory_path("Multimedia/Video"));
    assert(share_policy_directory_path("Città/Foto d'estate (2026)"));
    assert(!share_policy_directory_path("Multimedia/Video/"));
    assert(!share_policy_directory_path("Multimedia/%U"));
    assert(json_object_set_new(value, "version", json_integer(2)) == 0);
    assert(json_object_set_new(value, "primary_groups", json_array()) == 0);
    assert(share_policy_parse(value, "data", &policy) && policy.primary_by_group && !policy.primary.group_count);
    assert(share_policy_state_format(&policy) == 2);
    json_t *rules = json_array();
    assert(rules);
    for (unsigned index = 0; index < SHARE_POLICY_MAX_GROUPS; index++) {
        char name[16];
        snprintf(name, sizeof(name), "group%u", index);
        json_t *rule = json_pack("{s:s,s:i,s:s}", "name", index ? name : "revival-admin",
                                 "gid", 3100 + (int)index, "permission", "write");
        assert(rule && json_array_append_new(rules, rule) == 0);
    }
    json_t *shares = json_object_get(value, "shares");
    assert(json_array_append_new(shares, make_share(0, rules)) == 0);
    for (unsigned index = 1; index < SHARE_POLICY_MAX_SHARES; index++)
        assert(json_array_append_new(shares, make_share(index, json_array())) == 0);
    assert(share_policy_parse(value, "data", &policy));
    assert(policy.count == SHARE_POLICY_MAX_SHARES && policy.shares[0].group_count == SHARE_POLICY_MAX_GROUPS);
    assert(json_array_append_new(shares, make_share(SHARE_POLICY_MAX_SHARES, json_array())) == 0);
    assert(!share_policy_parse(value, "data", &policy) && !policy.count);
    assert(json_array_remove(shares, SHARE_POLICY_MAX_SHARES) == 0);
    assert(json_array_append(rules, json_array_get(rules, 0)) == 0);
    assert(!share_policy_parse(value, "data", &policy) && !policy.count);
    json_decref(value);
    value = record("[{\"name\":\"Video\",\"directory\":\"Multimedia/Video\",\"groups\":[]}]");
    assert(share_policy_parse(value, "data", &policy) && share_policy_state_format(&policy) == 2);
    json_decref(value);
}

static void test_extended_ids(void)
{
    struct share_policy policy;
    writers[0]="bob";
    for (int id=3116; id<=3356; id++) {
        char row[192];
        snprintf(row, sizeof(row),
            "[{\"name\":\"Test\",\"directory\":\"Test\",\"groups\":["
            "{\"name\":\"editors\",\"gid\":%d,\"permission\":\"read\"}]}]", id);
        json_auto_t *value=record(row);
        assert(share_policy_parse(value, "data", &policy) == (id<=3355));
        if (id>3355) continue;
        writers_gid=id;
        assert(share_policy_permission(&policy.shares[0], "bob")==SHARE_READ);
        writers_gid=3102;
        assert(share_policy_permission(&policy.shares[0], "bob")==SHARE_NONE);
    }
}

int main(void)
{
    test_grants();
    test_invalid_policy();
    test_limits();
    test_extended_ids();
    puts("PASS Samba share policy validation, POSIX group grants and revocation");
    return 0;
}
