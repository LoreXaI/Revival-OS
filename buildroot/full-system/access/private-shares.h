/* Included by revival-access.c. All writes run under the existing exclusive
 * state lock and Samba lifecycle. The legacy JSON remains readable on return
 * to older firmware. Its reader cannot publish the private tree. */
#ifndef REVIVAL_PRIVATE_SHARES_H
#define REVIVAL_PRIVATE_SHARES_H
#include "private-volume.h"

#define PRIVATE_LIMIT 6
#define PRIVATE_BYTES 2048

struct private_area {
    struct share_entry entry;
    char token[33];
    bool pending;
    bool conflict; /* Derived only. Never persist a legacy collision. */
};

struct private_catalog {
    size_t count;
    struct private_area areas[PRIVATE_LIMIT];
};

static inline const char *private_mode(const struct private_area *area)
{
    enum share_permission p = area->entry.groups[0].permission;
    return p == SHARE_WRITE ? "write" : p == SHARE_READ ? "read" : "off";
}

static inline bool private_decode(const json_t *row, bool stored, struct private_area *out)
{
    const char *group = field(row, "group"), *mode = field(row, "mode");
    const char *seal = field(row, "token");
    bool pending = stored && json_is_true(json_object_get(row, "pending"));
    json_int_t gid = json_integer_value(json_object_get(row, "gid"));
    if (!json_is_object(row) || json_object_size(row) != (stored ? 4u + pending : 3u) ||
        !account_name(group) || !strcmp(group, "revival-admin") ||
        gid <= MANAGED_FIRST_GID || gid > MANAGED_LAST_GID ||
        !mode || (strcmp(mode, "off") && strcmp(mode, "read") && strcmp(mode, "write")) ||
        (stored && (!seal || strlen(seal) != 32 || strspn(seal, "0123456789abcdef") != 32)))
        return false;
    *out = (struct private_area){0};
    struct share_entry *entry = &out->entry;
    entry->group_count = 1;
    strcpy(entry->groups[0].name, group);
    entry->groups[0].gid = gid;
    entry->groups[0].permission = !strcmp(mode, "write") ? SHARE_WRITE :
                                   !strcmp(mode, "read") ? SHARE_READ : SHARE_NONE;
    snprintf(entry->name, sizeof(entry->name), "Privato-%u", (unsigned)gid);
    if (pending && entry->groups[0].permission != SHARE_NONE) return false;
    out->pending = pending;
    if (stored) strcpy(out->token, seal);
    return true;
}

static inline bool private_load(int fd, struct private_catalog *catalog)
{
    json_auto_t *list = json_loadfd(fd, JSON_REJECT_DUPLICATES, NULL);
    if (!json_is_array(list) || !json_array_size(list) || json_array_size(list) > PRIVATE_LIMIT)
        return false;
    size_t i;
    json_t *row;
    json_array_foreach(list, i, row) {
        struct private_area *area = &catalog->areas[i];
        if (!private_decode(row, true, area)) return false;
        for (size_t j = 0; j < i; ++j)
            if (area->entry.groups[0].gid == catalog->areas[j].entry.groups[0].gid)
                return false;
    }
    catalog->count = json_array_size(list);
    return true;
}

static inline json_t *private_record(const struct private_catalog *catalog)
{
    json_t *list = json_array();
    if (!list) return NULL;
    for (size_t i = 0; i < catalog->count; ++i) {
        const struct private_area *a = &catalog->areas[i];
        const struct share_group *g = &a->entry.groups[0];
        json_auto_t *item = json_pack("{s:s,s:i,s:s,s:s}", "group", g->name,
                "gid", (int)g->gid, "mode", private_mode(a), "token", a->token);
        if (!item || (a->pending && json_object_set_new(item, "pending", json_true())) ||
            json_array_append(list, item)) {
            json_decref(list);
            return NULL;
        }
    }
    return list;
}

static inline bool private_store(int fd, const struct private_catalog *catalog)
{
    if (!catalog->count) return false;
    json_auto_t *list = private_record(catalog);
    char data[PRIVATE_BYTES];
    size_t n = list ? json_dumpb(list, data, sizeof(data), JSON_COMPACT | JSON_SORT_KEYS) : 0;
    return n && n <= sizeof(data) && write(fd, data, n) == (ssize_t)n;
}

static inline bool private_conflicts(struct private_catalog *catalog,
                                     const struct share_policy *policy, const char *primary)
{
    bool new_conflict = false;
    for (size_t i = 0; i < catalog->count; ++i) {
        struct private_area *area = &catalog->areas[i];
        const char *name = area->entry.name;
        bool conflict = !strcasecmp(primary, name) || share_policy_find(policy, name);
        new_conflict |= conflict && !area->conflict;
        area->conflict = conflict;
    }
    return new_conflict;
}

static inline bool private_names_ok(const struct private_catalog *catalog,
                                    const struct share_policy *policy, const char *primary)
{
    for (size_t i = 0; i < catalog->count; ++i) {
        const char *name = catalog->areas[i].entry.name;
        if (!strcasecmp(primary, name) || share_policy_find(policy, name)) return false;
    }
    return true;
}
#endif
