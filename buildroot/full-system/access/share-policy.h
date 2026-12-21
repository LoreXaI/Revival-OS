#ifndef REVIVAL_SHARE_POLICY_H
#define REVIVAL_SHARE_POLICY_H

#include <jansson.h>
#include <stdbool.h>
#include <sys/types.h>

#define PRIVATE_SHARES_FILE "private-areas-v1.json"
#define SHARE_POLICY_MAX_SHARES 16
/* Grants per share and concurrent native groups stay bounded independently
 * of the lifetime allocation range. */
#define SHARE_POLICY_MAX_GROUPS 16
#define MANAGED_FIRST_GID 3100
#define MANAGED_LAST_GID 3355
#define SHARE_POLICY_MAX_NAME 32
#define SHARE_POLICY_MAX_DIRECTORY 64
#define SHARE_POLICY_MAX_PATH 255
#define SHARE_POLICY_MAX_GROUP_NAME 24

enum share_permission { SHARE_NONE, SHARE_READ, SHARE_WRITE };

struct share_group {
    char name[SHARE_POLICY_MAX_GROUP_NAME + 1];
    gid_t gid;
    enum share_permission permission;
};

struct share_entry {
    char name[SHARE_POLICY_MAX_NAME + 1];
    char directory[SHARE_POLICY_MAX_PATH + 1];
    bool encryption_optional;
    size_t group_count;
    struct share_group groups[SHARE_POLICY_MAX_GROUPS];
};

struct share_policy {
    bool primary_by_group;
    struct share_entry primary;
    size_t count;
    struct share_entry shares[SHARE_POLICY_MAX_SHARES];
};

/* The caller handles an absent policy and passes the current legacy share name.
 * The output count is zero on failure. Decode JSON with JSON_REJECT_DUPLICATES. */
bool share_policy_parse(const json_t *record, const char *legacy_name, struct share_policy *out);
unsigned share_policy_state_format(const struct share_policy *policy);
const struct share_entry *share_policy_find(const struct share_policy *policy, const char *name);
bool share_policy_directory_name(const char *name);
bool share_policy_directory_path(const char *path);

/* Require a verified native publication held stable for NSS lookups. A removed
 * group may only be retained with the same grant on the same share. */
bool share_policy_groups_current(const struct share_policy *policy, const struct share_policy *previous);
enum share_permission share_policy_permission(const struct share_entry *share, const char *username);

#endif
