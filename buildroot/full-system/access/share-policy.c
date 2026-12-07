#define _POSIX_C_SOURCE 200809L
#include "share-policy.h"

#include <grp.h>
#include <string.h>
#include <strings.h>

#define MANAGED_FIRST_GID 3100
#define ADMIN_GROUP "revival-admin"

static const char *string_field(const json_t *object, const char *key, size_t max)
{
    const json_t *value = json_object_get(object, key);
    const char *text = json_string_value(value);
    size_t length = json_string_length(value);
    return text && length && length <= max && strlen(text) == length ? text : NULL;
}

static bool ascii_alnum(char character)
{
    return (character >= 'a' && character <= 'z') ||
           (character >= 'A' && character <= 'Z') ||
           (character >= '0' && character <= '9');
}

static bool valid_share_name(const char *name)
{
    static const char *const reserved[] = {"global", "homes", "printers", "ipc", "admin"};
    static const char charset[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-";
    if (!name || !ascii_alnum(name[0]) || strspn(name, charset) != strlen(name))
        return false;
    for (size_t index = 0; index < sizeof(reserved) / sizeof(*reserved); index++)
        if (!strcasecmp(name, reserved[index]))
            return false;
    return true;
}

bool share_policy_directory_name(const char *name)
{
    static const char charset[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 ._-";
    return name && ascii_alnum(name[0]) && strlen(name) <= SHARE_POLICY_MAX_DIRECTORY &&
           strspn(name, charset) == strlen(name) &&
           name[strlen(name) - 1] != ' ';
}

bool share_policy_directory_path(const char *path)
{
    if (!path || strlen(path) > SHARE_POLICY_MAX_PATH)
        return false;
    for (const char *component = path; ; ) {
        const char *separator = strchr(component, '/');
        size_t length = separator ? (size_t)(separator - component) : strlen(component);
        if (!length || component[0] == ' ' || component[length - 1] == ' ' ||
            (length == 1 && component[0] == '.') || (length == 2 && !memcmp(component, "..", 2)))
            return false;
        /* Path values are emitted directly into smb.conf. Disallow INI
         * delimiters, Samba substitutions and ASCII control characters. */
        for (size_t index = 0; index < length; index++) {
            unsigned char character = component[index];
            if (character < 128 && !ascii_alnum(character) && !strchr(" ._-'()", character))
                return false;
        }
        if (!separator)
            return true;
        component = separator + 1;
    }
}

static bool valid_group_name(const char *name)
{
    static const char charset[] = "abcdefghijklmnopqrstuvwxyz0123456789_-";
    static const char *const reserved[] = {"root", "revival", "nobody", "administrator", "guest"};
    if (!name || name[0] < 'a' || name[0] > 'z' || strspn(name, charset) != strlen(name))
        return false;
    for (size_t index = 0; index < sizeof(reserved) / sizeof(*reserved); index++)
        if (!strcmp(name, reserved[index]))
            return false;
    return true;
}

static enum share_permission parse_permission(const char *name)
{
    if (name && !strcmp(name, "read"))
        return SHARE_READ;
    if (name && !strcmp(name, "write"))
        return SHARE_WRITE;
    return SHARE_NONE;
}

static bool parse_group(const json_t *record, struct share_group *group)
{
    if (!json_is_object(record) || json_object_size(record) != 3)
        return false;
    const char *name = string_field(record, "name", SHARE_POLICY_MAX_GROUP_NAME);
    const json_t *id = json_object_get(record, "gid");
    json_int_t gid = json_integer_value(id);
    enum share_permission permission = parse_permission(string_field(record, "permission", 5));
    if (!valid_group_name(name) || !json_is_integer(id) || gid < MANAGED_FIRST_GID ||
        gid >= MANAGED_FIRST_GID + SHARE_POLICY_MAX_GROUPS ||
        ((gid == MANAGED_FIRST_GID) != (!strcmp(name, ADMIN_GROUP))) || permission == SHARE_NONE)
        return false;

    strcpy(group->name, name);
    group->gid = (gid_t)gid;
    group->permission = permission;
    return true;
}

static bool parse_groups(const json_t *groups, struct share_entry *share)
{
    if (!json_is_array(groups) || json_array_size(groups) > SHARE_POLICY_MAX_GROUPS)
        return false;
    size_t index;
    json_t *rule;
    json_array_foreach(groups, index, rule) {
        struct share_group *group = &share->groups[index];
        if (!parse_group(rule, group))
            return false;
        for (size_t earlier = 0; earlier < index; earlier++)
            if (group->gid == share->groups[earlier].gid || !strcmp(group->name, share->groups[earlier].name))
                return false;
    }
    share->group_count = json_array_size(groups);
    return true;
}

static bool parse_encryption(const json_t *record, const char *key, struct share_entry *share)
{
    if (!json_object_get(record, key))
        return true;
    const char *encryption = string_field(record, key, sizeof("if_required") - 1);
    if (!encryption)
        return false;
    share->encryption_optional = !strcmp(encryption, "if_required");
    return share->encryption_optional || !strcmp(encryption, "required");
}

static bool parse_share(const json_t *record, const char *legacy_name, struct share_entry *share)
{
    if (!json_is_object(record) || json_object_size(record) != 3u + !!json_object_get(record, "encryption"))
        return false;
    const char *name = string_field(record, "name", SHARE_POLICY_MAX_NAME);
    const char *directory = string_field(record, "directory", SHARE_POLICY_MAX_PATH);
    if (!valid_share_name(name) || !strcasecmp(name, legacy_name) || !share_policy_directory_path(directory) ||
        !parse_groups(json_object_get(record, "groups"), share) || !parse_encryption(record, "encryption", share))
        return false;
    strcpy(share->name, name);
    strcpy(share->directory, directory);
    return true;
}

bool share_policy_parse(const json_t *record, const char *legacy_name, struct share_policy *out)
{
    memset(out, 0, sizeof(*out));
    const json_t *version = json_object_get(record, "version");
    json_int_t schema = json_integer_value(version);
    if (!legacy_name || !json_is_integer(version) || (schema != 1 && schema != 2) ||
        json_object_size(record) != (schema == 1 ? 2u : 3u) + !!json_object_get(record, "primary_encryption") ||
        !parse_encryption(record, "primary_encryption", &out->primary))
        return false;
    if (schema == 2) {
        if (!parse_groups(json_object_get(record, "primary_groups"), &out->primary))
            return false;
        out->primary_by_group = true;
    }
    const json_t *shares = json_object_get(record, "shares");
    if (!json_is_array(shares) || json_array_size(shares) > SHARE_POLICY_MAX_SHARES)
        return false;

    size_t index;
    json_t *row;
    json_array_foreach(shares, index, row) {
        struct share_entry *share = &out->shares[index];
        if (!parse_share(row, legacy_name, share))
            return false;
        for (size_t earlier = 0; earlier < index; earlier++)
            if (!strcasecmp(share->name, out->shares[earlier].name) ||
                !strcasecmp(share->directory, out->shares[earlier].directory))
                return false;
    }
    out->count = json_array_size(shares);
    return true;
}

unsigned share_policy_state_format(const struct share_policy *policy)
{
    if (policy->primary_by_group)
        return 2;
    for (size_t index = 0; index < policy->count; index++)
        if (!share_policy_directory_name(policy->shares[index].directory))
            return 2;
    return 1;
}

const struct share_entry *share_policy_find(const struct share_policy *policy, const char *name)
{
    if (name)
        for (size_t index = 0; index < policy->count; index++)
            if (!strcasecmp(name, policy->shares[index].name))
                return &policy->shares[index];
    return NULL;
}

static bool published_group(const struct share_group *rule, struct group *group,
                            char *buffer, size_t size)
{
    struct group *result;
    return getgrnam_r(rule->name, group, buffer, size, &result) == 0 &&
           result && group->gr_gid == rule->gid && !strcmp(group->gr_name, rule->name);
}

static bool retained_grant(const struct share_entry *previous, const struct share_group *rule)
{
    if (previous)
        for (size_t index = 0; index < previous->group_count; index++) {
            const struct share_group *old = &previous->groups[index];
            if (old->gid == rule->gid && old->permission == rule->permission && !strcmp(old->name, rule->name))
                return true;
        }
    return false;
}

static bool entry_groups_current(const struct share_entry *share, const struct share_entry *previous)
{
    char buffer[2048];
    struct group group;
    for (size_t index = 0; index < share->group_count; index++) {
        const struct share_group *rule = &share->groups[index];
        if (!published_group(rule, &group, buffer, sizeof(buffer)) && !retained_grant(previous, rule))
            return false;
    }
    return true;
}

bool share_policy_groups_current(const struct share_policy *policy, const struct share_policy *previous)
{
    if (!entry_groups_current(&policy->primary, previous ? &previous->primary : NULL))
        return false;
    for (size_t index = 0; index < policy->count; index++) {
        const struct share_entry *share = &policy->shares[index];
        const struct share_entry *old = previous ? share_policy_find(previous, share->name) : NULL;
        if (!entry_groups_current(share, old && !strcmp(old->directory, share->directory) ? old : NULL))
            return false;
    }
    return true;
}

enum share_permission share_policy_permission(const struct share_entry *share, const char *username)
{
    if (!share || !username)
        return SHARE_NONE;
    char buffer[2048];
    struct group group;
    enum share_permission permission = SHARE_NONE;
    for (size_t index = 0; index < share->group_count; index++) {
        const struct share_group *rule = &share->groups[index];
        if (rule->permission <= permission || !published_group(rule, &group, buffer, sizeof(buffer)))
            continue;
        for (char **member = group.gr_mem; member && *member; member++) {
            if (!strcmp(username, *member)) {
                permission = rule->permission;
                break;
            }
        }
        if (permission == SHARE_WRITE)
            break;
    }
    return permission;
}
