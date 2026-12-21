#ifndef ETH06_HEALTH_H
#define ETH06_HEALTH_H
#include <stddef.h>
#include <stdint.h>
/* Complete reads only. Failures must be represented by {NULL,0}. */
struct bytes { const char *p; size_t n; };
struct health_md {
    struct bytes gate, uptime, mounts, action, level, disks, min, max,
                 speed_min, speed_max, degraded, mismatch, ext4_errors;
};
enum presence { UNREADABLE=0, ABSENT, PRESENT };
struct health_members {
    struct bytes uptime, diskseq[2], publication, state[2];
    enum presence shutdown, maintenance, layout_hold, layout_pending;
};
enum partial { HALT=0, REQUIRE_THERMAL, REQUIRE_IDENTITY, REQUIRE_OBSERVATIONS };
enum partial health_md_check(const struct health_md *md);
enum partial health_member_check(const struct health_members *members, unsigned ages[2]);
enum partial health_after_identity(struct bytes fresh_action);
int health_prefix(char *buf, size_t cap, unsigned sequence, uint64_t pid, uint64_t start);
int guard_health(int argc,char **argv);
#endif
