/* Each private share has one immutable group binding.
 * Neither directory names nor Samba configuration fragments come from the UI.
 * Only authentication by a linked native account can yield a connection. */
#ifndef REVIVAL_PRIVATE_PUBLICATION_H
#define REVIVAL_PRIVATE_PUBLICATION_H
static bool private_group_current(const struct share_group *g)
{
    char buffer[2048];
    struct group row, *match = NULL;
    return getgrnam_r(g->name, &row, buffer, sizeof(buffer), &match) == 0 &&
           match && match->gr_gid == g->gid && !strcmp(match->gr_name, g->name);
}

static json_t *private_members(const struct state *state, const struct private_area *a)
{
    json_t *users = json_object_get(state->record, "native");
    json_t *list = json_array(), *user;
    if (!list) return NULL;
    size_t i;
    json_array_foreach(users, i, user) {
        const char *name = field(user, "name");
        if (granted(user, true) && native_unlocked(name) &&
            smb_permission(user, &a->entry) != SHARE_NONE &&
            json_array_append_new(list, json_string(name))) {
            json_decref(list);
            return NULL;
        }
    }
    return list;
}

/* Called with a verified publication lock, including during testparm.
 * An empty list never becomes an unrestricted Samba service. */
static bool emit_private(FILE *fp, const struct state *state, bool writable)
{
    for (size_t i = 0; i < state->private.count; ++i) {
        const struct private_area *a = &state->private.areas[i];
        const struct share_group *g = &a->entry.groups[0];
        if (a->conflict || a->pending || g->permission == SHARE_NONE || !private_group_current(g) ||
            !private_area_valid(g->gid, a->token)) continue;
        json_auto_t *members = private_members(state, a);
        if (!members) return false;
        if (!json_array_size(members)) continue;
        bool rw = writable && g->permission == SHARE_WRITE && private_volume_ready();
        fprintf(fp, "\n[%s]\n    path = " PRIVATE_ROOT "/g%u\n"
#ifdef PRIVATE_RAID
            "    force group = _rvprivate\n"
#endif
            "    server smb encrypt = required\n    guest ok = no\n    browseable = no\n"
            "    follow symlinks = no\n    wide links = no\n    nt acl support = no\n"
            "    create mask = 0660\n    force create mode = 0660\n"
            "    directory mask = 02770\n    force directory mode = 02770\n"
            "    read only = %s\n    valid users =", a->entry.name, (unsigned)g->gid, rw ? "no" : "yes");
        size_t j;
        json_t *member;
        json_array_foreach(members, j, member)
            fprintf(fp, "%s%s", j ? ", " : " ", json_string_value(member));
        fputc('\n', fp);
    }
    return !ferror(fp);
}

static bool private_report(json_t *result, const struct state *state)
{
    const char *volume = state->private_invalid ? "unavailable" : private_volume_ready() ? "ready" :
                         private_volume_available(false) ? "read-only" : "unavailable";
    if (state->private_invalid && json_object_set_new(result, "private_catalog_error", json_true())) return false;
    if (json_object_set_new(result, "private_volume", json_string(volume)) ||
        json_object_set_new(result, "private_areas", json_array())) return false;
    int lock = state->private.count ? verified_publication() : -1;
    bool valid = true;
    for (size_t i = 0; valid && i < state->private.count; ++i) {
        const struct private_area *a = &state->private.areas[i];
        const struct share_group *g = &a->entry.groups[0];
        bool ready = !a->conflict && !a->pending && lock >= 0 && private_group_current(g) && private_area_valid(g->gid, a->token);
        json_auto_t *list = ready ? private_members(state, a) : json_array();
        valid = list && json_array_append_new(json_object_get(result, "private_areas"),
            json_pack("{s:s,s:i,s:s,s:s,s:b,s:O}", "group", g->name, "gid", (int)g->gid,
                      "name", a->entry.name, "mode", private_mode(a),
                      "available", ready, "members", list)) == 0;
        if (valid && a->conflict)
            valid = !json_object_set_new(json_array_get(json_object_get(result, "private_areas"), i),
                                         "conflict", json_true());
        if (valid && a->pending)
            valid = !json_object_set_new(json_array_get(json_object_get(result, "private_areas"), i),
                                         "pending", json_true());
    }
    if (lock >= 0) close(lock);
    return valid;
}

/* Plan first. Provision a new directory only after revision, group, name
 * and service checks, never by importing a pre-existing path. */
static int private_plan(struct state *state, json_t *change, const struct share_policy *policy,
                        struct private_area **create)
{
    struct private_area a;
    if (!private_decode(change, false, &a))
        return fail(INVALID, "private_area_invalid");
    const struct share_group *g = &a.entry.groups[0];
    struct private_catalog *catalog = &state->private;
    size_t index = 0;
    while (index < catalog->count && catalog->areas[index].entry.groups[0].gid != g->gid)
        index++;
    bool fresh = index == catalog->count;
    if (fresh && index == PRIVATE_LIMIT)
        return fail(CONFLICT, "private_area_limit");
    if (fresh ? g->permission == SHARE_NONE : strcmp(g->name, catalog->areas[index].entry.groups[0].name))
        return fail(CONFLICT, "private_area_conflict");
    bool retry = !fresh && catalog->areas[index].pending;
    if (retry && g->permission == SHARE_NONE)
        return fail(CONFLICT, "private_area_pending");
    if (!fresh) {
        a.conflict = catalog->areas[index].conflict;
        if (a.conflict && g->permission != SHARE_NONE)
            return fail(CONFLICT, "private_area_conflict");
        strcpy(a.token, catalog->areas[index].token);
    }
    if (g->permission != SHARE_NONE) {
        int lock = verified_publication();
        bool current = lock >= 0 && private_group_current(g);
        if (lock >= 0) close(lock);
        if (!current || ((fresh || retry || g->permission == SHARE_WRITE) && !private_volume_ready()) ||
            (!fresh && !retry && !private_area_valid(g->gid, a.token)))
            return fail(UNAVAILABLE, "private_area_unavailable");
    }
    catalog->areas[index] = a;
    if (fresh || retry) *create = &catalog->areas[index];
    if (fresh) ++catalog->count;
    if (private_conflicts(catalog, policy, state->share))
        return fail(CONFLICT, "private_area_conflict");
    return OK;
}
#endif
