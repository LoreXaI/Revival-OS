#ifndef ETH06_HEALTH_THERMAL_H
#define ETH06_HEALTH_THERMAL_H
#include "health.h"

/* Every observation is mandatory. Zero-initialized fixtures always stop.
 * In particular, stat failures are distinct from absence, and generic
 * lock errors are distinct from a lock held by another open file. */
enum thermal_profile { UNKNOWN_PROFILE, FULL_ONLY, STABLE };
enum lock_probe { LOCK_UNKNOWN, LOCK_FREE, REGULAR_NOFOLLOW_WOULD_BLOCK };
struct thermal_readings {
    enum thermal_profile profile;
    enum presence flock, setsid, timeout, runtime_symlink, stop, ttyS1_char;
    enum lock_probe worker_lock, controller_lock;
    struct bytes serial, threshold, state, uptime;
};
struct maintenance_readings {
    enum presence active, journal_active;
    struct bytes report;
};
enum thermal_step { THERMAL_HALT=0, REQUIRE_MAINTENANCE, REQUIRE_LISTENER };
enum thermal_step health_thermal_check(const struct thermal_readings *r);
enum thermal_step health_maintenance_check(const struct maintenance_readings *r);
#endif
