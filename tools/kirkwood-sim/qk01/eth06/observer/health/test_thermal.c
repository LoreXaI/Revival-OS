#include "health_thermal.h"
#include <stdio.h>
#define B(s) ((struct bytes){s,sizeof(s)-1})
#define TEST(x) do { ++tests; if(!(x)) {fprintf(stderr,"FAIL line %d\n",__LINE__);return 1;} } while(0)
#define STOP(f,v) do { struct thermal_readings t=r; t.f=v; TEST(health_thermal_check(&t)==THERMAL_HALT); } while(0)
#define MSTOP(f,v) do { struct maintenance_readings t=m; t.f=v; TEST(health_maintenance_check(&t)==THERMAL_HALT); } while(0)
#define HEAD "REVIVAL_THERMAL_CHECK observed "
#define FULL HEAD "full-write=submitted sensor=ok "
#define FAN(level) HEAD "fan-write=submitted sensor=ok mC=36000 level=" level " uptime_s=2000\n"
#define STATE FULL "mC=74999 uptime_s=1985\n"
#define SERIAL "serinfo:1.0\n0: uart:16550A mmio:0xf1012000\n1: uart:16550A MMIO:0x0000F1012100 irq:77\n"
#define STATUS(s) "{\"schema\":1,\"status\":\"" s "\",\"job\":null,\"missed\":null,\"jobs\":[{\"enabled\":true,\"state\":\"scheduled\",\"overdue\":false}],\"volumes\":[{\"status\":\"deferred\"}]}\n"
int main(void)
{
    int tests=0;
    struct thermal_readings r={
        FULL_ONLY,PRESENT,PRESENT,PRESENT,ABSENT,ABSENT,PRESENT,
        REGULAR_NOFOLLOW_WOULD_BLOCK,REGULAR_NOFOLLOW_WOULD_BLOCK,
        B(SERIAL),B("75000\n"),B(STATE),B("2000.99 777.00\n")};
    TEST(health_thermal_check(&r)==REQUIRE_MAINTENANCE);
    TEST(health_thermal_check(NULL)==THERMAL_HALT);
    STOP(profile,UNKNOWN_PROFILE); STOP(flock,ABSENT); STOP(setsid,ABSENT); STOP(timeout,UNREADABLE);
    STOP(runtime_symlink,PRESENT); STOP(stop,PRESENT); STOP(stop,UNREADABLE);
    STOP(worker_lock,LOCK_FREE); STOP(controller_lock,LOCK_FREE); STOP(worker_lock,LOCK_UNKNOWN);
    STOP(controller_lock,LOCK_UNKNOWN); STOP(ttyS1_char,ABSENT);
    STOP(serial,B("0: uart:16550A mmio:0xf1012100\n"));
    STOP(serial,B("1: uart:16550A mmio:0xf10121001\n"));
    STOP(serial,B("1: uart:16550A mmio:0xf1012000\n"));
    STOP(serial,B(SERIAL "1: mmio:0xf1012100\n"));
    STOP(serial,B("11: mmio:0xf1012100\n"));
    STOP(serial,B("1: prefixmmio:0xf1012100\n"));
    STOP(threshold,B("0\n")); STOP(threshold,B("125001\n")); STOP(threshold,B("75000x\n"));
    STOP(threshold,B("74999\n")); STOP(threshold,B("74998\n")); STOP(threshold,B("+75000\n"));
    STOP(state,B("REVIVAL_THERMAL_CHECK pending waiting-for-first-sample\n"));
    STOP(state,B(HEAD "full-write=failed sensor=ok mC=36000 uptime_s=2000\n"));
    STOP(state,B(HEAD "full-write=submitted sensor=failed mC=36000 uptime_s=2000\n"));
    STOP(state,B(FULL "mC=-1 uptime_s=2000\n"));
    STOP(state,B(FULL "mC=1 uptime_s=1984\n"));
    STOP(state,B(FULL "mC=1 uptime_s=2001\n"));
    STOP(state,B(FULL "mC=1 uptime_s=18446744073709551616\n"));
    STOP(state,B(STATE STATE)); STOP(state,B(FAN("low")));
    STOP(uptime,B("2001.00 777.00\n"));
    r.profile=STABLE;
    TEST(health_thermal_check(&r)==REQUIRE_MAINTENANCE);
    r.state=B(FAN("low")); TEST(health_thermal_check(&r)==REQUIRE_MAINTENANCE);
    r.state=B(FAN("medium")); TEST(health_thermal_check(&r)==REQUIRE_MAINTENANCE);
    r.state=B(FAN("high")); TEST(health_thermal_check(&r)==REQUIRE_MAINTENANCE);
    r.state=B(FAN("full")); TEST(health_thermal_check(&r)==REQUIRE_MAINTENANCE);
    STOP(state,B(FAN("auto"))); STOP(state,B(FULL "mC=1 level=low uptime_s=2000\n"));
    STOP(state,B(HEAD "fan-write=submitted sensor=ok mC=1 uptime_s=2000\n"));
    r.threshold=B("125000\n"); TEST(health_thermal_check(&r)==REQUIRE_MAINTENANCE);
    r.threshold=B("1\n");r.state=B(FULL "mC=0 uptime_s=2000\n");
    TEST(health_thermal_check(&r)==REQUIRE_MAINTENANCE);
    /* Canonical negative cases from the thermal service readiness fixtures. */
    r.threshold=B("55000\n");
    r.state=B(FULL "mC=35100 uptime_s=2000\n");
    TEST(health_thermal_check(&r)==REQUIRE_MAINTENANCE);
    STOP(state,((struct bytes){0}));
    STOP(state,B("REVIVAL_THERMAL_CHECK pending full-write=submitted sensor=ok mC=35100 uptime_s=2000\n"));
    STOP(state,B(HEAD "full-write=failed sensor=ok mC=35100 uptime_s=2000\n"));
    STOP(state,B(HEAD "full-write=submitted sensor=missing mC=35100 uptime_s=2000\n"));
    STOP(state,B(FULL "mC=55000 uptime_s=2000\n"));
    STOP(state,B(FULL "mC=35100 uptime_s=1980\n"));
    STOP(state,B(FULL "mC=35100 uptime_s=2020\n"));
    STOP(state,B(FULL "mC=35100 uptime_s=bad\n"));
    STOP(state,B(FULL "mC=35100 uptime_s=-1\n"));
    STOP(state,B("REVIVAL_THERMAL_CHECK pending full-write=submitted sensor=high mC=55000 uptime_s=2000\n"));
    STOP(state,B("REVIVAL_THERMAL_CHECK pending stopped\n"));
    STOP(state,B("REVIVAL_THERMAL_CHECK pending uart1-unavailable-or-mismapped\n"));
    STOP(state,B("REVIVAL_THERMAL_CHECK pending qcontrol-unavailable\n"));
    struct maintenance_readings m={ABSENT,ABSENT,B(STATUS("idle"))};
    TEST(health_maintenance_check(&m)==REQUIRE_LISTENER);
    TEST(health_maintenance_check(NULL)==THERMAL_HALT);
    MSTOP(active,PRESENT); MSTOP(journal_active,PRESENT); MSTOP(active,UNREADABLE);
    MSTOP(journal_active,UNREADABLE); MSTOP(report,B(STATUS("running"))); MSTOP(report,B(STATUS("error")));
    MSTOP(report,B("{\"status\":\"idle\",\"volumes\":[{\"status\":\"running\"}]}\n"));
    MSTOP(report,B("{\"status\":\"idle\",\"volumes\":[{\"status\" : \"error\"}]}\n"));
    MSTOP(report,B("{\"status\":\"idle\",\"volumes\":[{\"status\":\"error\"}]}\n"));
    MSTOP(report,B("{\"status\":\"idle\",\"status\":\"disabled\"}\n"));
    MSTOP(report,B("{\"status\":null}\n")); MSTOP(report,B(STATUS("unknown")));
    MSTOP(report,B("{\"volumes\":[{\"status\":\"idle\"}]}\n"));
    MSTOP(report,B(STATUS("idle") STATUS("error"))); MSTOP(report,B(STATUS("idle") "\0\n"));
    MSTOP(report,B("{\"status\":\"idle\",}\n")); MSTOP(report,B("{\"status\":\"idle\"\n"));
    MSTOP(report,B("{\"status\":\"idle\",\"job\":[[[[[[[[[[[[[[[[[[[[0]]]]]]]]]]]]]]]]]]]]}\n"));
    m.report=B(STATUS("deferred")); TEST(health_maintenance_check(&m)==REQUIRE_LISTENER);
    m.report=B(STATUS("disabled")); TEST(health_maintenance_check(&m)==REQUIRE_LISTENER);
    for(size_t n=0;n<m.report.n;n++) MSTOP(report.n,n);
    for(size_t n=0;n<r.state.n;n++) STOP(state.n,n);
    printf("%d assertions PASS, thermal and maintenance fixtures only\n",tests);
    return 0;
}
