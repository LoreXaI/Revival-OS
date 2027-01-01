#!/usr/bin/env python3
"""Exercise ATA attribution and the native MD observer's decision on scoped samples."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
EMPTY = "No self-tests have been logged.  [To run self-tests, use: smartctl -t]\n"
STANDARD = "SMART Self-test log structure revision number 1\n"
EXTENDED = "SMART Extended Self-test Log Version: 1 (1 sectors)\n"
PASSED = "Short offline Completed without error 00% 1234 -"
ABORTED = "Short offline Interrupted (host reset) 90% 1234 -"
WRONG_TEST = "Extended offline Completed without error 00% 1234 -"
FAILED = "Short offline Completed: read failure 90% 1234 3981931"


def log(*rows, header=STANDARD):
    return header + ("".join(f"#{index:2}  {row}\n" for index, row in enumerate(rows, 1)) or EMPTY)


def exercise_load(directory, busybox):
    source = (HERE / "revival-storage-maintenance").read_text()
    helpers = source[source.index("\ndisk_sample() {"):source.index("\ndisk_power() {")]
    preflight = source[source.index("\nmaintenance_protected() {"):source.index("\nstart_smart() {")]
    script = directory / "load.sh"
    script.write_text(helpers + preflight + r"""
set -eu
level=raid5 member_count=3
job=$1 admission=$2 disk0=$PWD/sdb disk1=$PWD/sdc proc=$PWD/proc sys=$PWD/sys md=$PWD/md
run=$PWD/run state=$PWD/state
disks="$disk0 $disk1"
raid_idle() { return 0; }
lock_volumes() { return 0; }
cpu_busy_percent=60 network_busy_mib_s=2
read_attribute() { if [ "$1" = "$md/sync_action" ]; then printf idle; else cat "$1"; fi; }
same_topology() { return 0; }
storage_guard() { protect_fresh=1 protect_token=fixture; }
check_members() {
    if [ -n "$FINAL" ]; then printf '%s\n' "$FINAL" > "$disk1/stat"; fi
    return 0
}
sleep() {
    [ "$1" = 2 ]
    printf '%s\n' "$AFTER" > "$disk1/stat"
    printf 'cpu %s 0 0 200 0 0 0 0\n' "$CPU" > "$proc/stat"
    printf '%s\n' "$RX" > "$sys/class/net/eth0/statistics/rx_bytes"
}
if preflight; then printf allowed; else printf '%s' "$reason"; fi
""")
    for path in ("run", "sdb", "sdc", "proc", "sys/class/net/eth0/statistics"):
        (directory / path).mkdir(parents=True)

    def stat(reads=10, sectors=80, pending=0, busy=100, weighted=150, flush=0):
        return f"  {reads}  0 {sectors} 80 10 0 80 20 {pending} {busy} {weighted} 0 0 0 0 {flush} 0"

    def sample(job, mode, expected, before=stat(), after=stat(), final="", cpu=100, rx=0):
        (directory / "sdb/stat").write_text(stat() + "\n")
        (directory / "sdc/stat").write_text(before + "\n")
        (directory / "proc/stat").write_text("cpu 100 0 0 100 0 0 0 0\n")
        for field in ("rx_bytes", "tx_bytes"):
            (directory / f"sys/class/net/eth0/statistics/{field}").write_text("0\n")
        env = os.environ | dict(AFTER=after, FINAL=final, CPU=str(cpu), RX=str(rx))
        run = subprocess.run([busybox, "sh", script, job, mode], cwd=directory, env=env,
                             text=True, capture_output=True, timeout=5, check=True)
        assert run.stdout == expected, (job, mode, expected, run, before, after)

    light = stat(11, 88, busy=104, weighted=154)
    queued = stat(pending=1)
    active = stat(11, 88, pending=1, busy=1099, weighted=2149)
    saturated = stat(80, 640, pending=4, busy=2100, weighted=8150)
    for job in ("smart-short", "smart-long", "raid-check"):
        sample(job, "preferred", "allowed")
        sample(job, "preferred", "busy", after=light)
        sample(job, "preferred", "busy", final=queued)
        sample(job, "ordinary", "allowed", after=light)
        sample(job, "ordinary", "allowed", before=queued, after=active)
        sample(job, "ordinary", "busy", after=stat(11, 88, busy=1100))
        sample(job, "ordinary", "busy", after=stat(11, 88, weighted=2150))
        sample(job, "ordinary", "allowed" if job == "smart-short" else "load", cpu=250)
        sample(job, "ordinary", "allowed" if job == "smart-short" else "network", rx=4194304)
        sample(job, "overdue", "allowed", before=queued, after=saturated, cpu=500, rx=8388608)
    for mode in ("ordinary", "overdue"):
        sample("smart-short", mode, "disk_stalled", before=queued, after=stat(pending=1, busy=2000))
        sample("smart-short", mode, "allowed", before=queued, after=stat(pending=1, flush=1))
        sample("smart-short", mode, "disk_stats", before="0 1 2")
        sample("smart-short", mode, "disk_stats", after=stat(busy=99))
        sample("smart-short", mode, "disk_stats", after=stat(sectors=79))
        sample("smart-short", mode, "disk_stats", final=stat(pending="invalid"))


def exercise_member_probes(busybox):
    source = (HERE / "revival-storage-maintenance").read_text()
    script = source[source.index("\ncheck_members() {"):source.index("\nmaintenance_protected() {")] + r"""
set -eu
job=$1
disks="diskA diskB"
first=$3 second=$4
disk_power() { if [ "$1" = diskA ]; then printf '%s' "$first"; else printf '%s' "$second"; fi; }
smart_status() { disk_power "$1"; [ "$(disk_power "$1")" != error ]; }
if check_members "$2"; then printf allowed; else printf '%s' "$reason"; fi
"""
    for job, probe, first, second, expected in (
        ("smart-short", "disk_power", "spinning", "spinning", "allowed"),
        ("smart-short", "disk_power", "spinning", "standby", "standby"),
        ("smart-short", "disk_power", "spinning", "passed", "unsupported"),
        ("smart-short", "smart_status", "failed", "passed", "allowed"),
        ("smart-long", "smart_status", "interrupted", "failed", "allowed"),
        ("raid-check", "smart_status", "failed", "passed", "identity"),
        ("smart-long", "smart_status", "health-failed", "failed", "identity"),
        ("smart-short", "smart_status", "failed", "running", "busy"),
        ("smart-long", "smart_status", "failed", "unknown", "unsupported"),
        ("smart-short", "smart_status", "unknown", "failed", "unsupported"),
        ("smart-short", "smart_status", "failed", "", "unsupported"),
        ("smart-short", "smart_status", "passed", "spinning", "unsupported"),
        ("smart-short", "smart_status", "error", "passed", "unsupported"),
    ):
        run = subprocess.run([busybox, "sh", "-c", script, "probe", job, probe, first, second],
                             text=True, capture_output=True, timeout=5, check=True)
        assert run.stdout == expected, (job, probe, first, second, run)


def exercise_smart(directory, busybox):
    source = (HERE / "revival-storage-maintenance").read_text()
    native = source[source.index("\nsmart_status() {"):source.index("\nstart_check() {")]
    script = directory / "smart.sh"
    script.write_text("""
set -eu
. "$1"
runtime=$PWD/run run=$PWD/run state=$PWD/state
dev=/dev md=/md level=raid1 array=/mock member_count=2
shared_runtime=$runtime sequences="3 4"
disks="/disks/sdb /disks/sdc"
boot=test-boot job=smart-${TEST_TYPE:-short} slot=2026-49 array_id=2 disk_id0=3 disk_id1=4 role=${ROLE:-1}
started=12345678
read_attribute() {
    if [ -e "$PWD/suspended" ] && [ "${1##*/}" = runtime_status ]; then printf suspended; return; fi
    case "$1" in */sync_action) printf idle;; *) printf active;; esac
}
same_topology() { [ ! -e "$PWD/replaced" ]; }
maintenance_token=fixture
storage_guard() { protect_fresh=${FRESH:-1} protect_maintenance=${PROTECTED:-0} protect_token=${TOKEN:-fixture}; }
clear_active() { rm -f "$runtime/active"; }
queue_reason() { [ "$1" = "$job" ] && [ "$2" = "$reason" ]; }
prior_members_passed() {
    [ "${FIRST_MEMBER:-passed}" = passed ]
}
storage_smart_private() { [ -f "$1" ] && [ ! -L "$1" ]; }
smart_attempt_age() {
    [ "${AGE:-0}" != invalid ] && printf '%s\\n' "${AGE:-0}"
}
mark_active() { printf '%s\\n' "$job" > "$runtime/active"; }
save_active() { mark_active; printf '%s\\n' "$phase" >> "$PWD/trace"; }
finish() { printf 'result %s\\n' "$1" >> "$PWD/trace"; }
notice() { printf 'notice %s %s\\n' "$1" "$2" >> "$PWD/trace"; }
publish() { printf 'status %s%s\\n' "$1" "${3:+ $3}" >> "$PWD/trace"; }
smart_trace_start() { :; }
smart_sample() { :; }
park_smart() { printf 'parked\\n' >> "$PWD/trace"; }
storage_smart() {
    case "$1" in
        -H)
            [ "$2" = -c ]
            if [ -e "$PWD/issued" ] && [ "${SUSPEND_AFTER_STATUS:-0}" = 1 ]; then : > "$PWD/suspended"; fi
            printf 'SMART overall-health self-assessment test result: PASSED\\n'
            printf 'Self-test execution status:      (%s) fixture\\n' "$(cat "$PWD/code")"
            ;;
        -b)
            [ "$1:$2:$3" = '-b:exit:-l' ]
            case "$4" in
                xselftest,selftest)
                    if [ "${EXTENDED_BROKEN:-0}" = 1 ]; then
                        printf 'Read SMART Extended Self-test Log failed\\n'
                        return 4
                    fi
                    ;;
                selftest) [ "${EXTENDED_BROKEN:-0}" = 1 ] ;;
                *) return 2 ;;
            esac
            if [ -e "$PWD/issued" ]; then
                cat "$PWD/after"
                if [ -e "$PWD/replaced-when-reading" ]; then : > "$PWD/replaced"; fi
                return "${LOG_EXIT:-0}"
            fi
            cat "$PWD/before"
            ;;
        -t)
            [ "$2" = "${TEST_TYPE:-short}" ]
            : > "$PWD/issued"
            printf 'command\\n' >> "$PWD/trace"
            printf 'Testing has begun.\\n'
            ;;
        *) return 2 ;;
    esac
}
""" + native + """
maintenance_bbl() { [ "${BBL_RC:-0}" = 0 ]; }
mkdir "$runtime"
start_smart
if [ -e "$PWD/issued" ]; then
    case "${AFTER_START:-}" in
        intent) phase=intent ;;
        removed-baseline) rm "$runtime/smart-before" ;;
        changed-member) disk_id1=9 ;;
        replaced-when-reading) : > "$PWD/replaced-when-reading" ;;
    esac
    printf '%s\\n' "${AFTER_CODE:-0}" > "$PWD/code"
    poll_smart
fi
""")

    def run_case(name, before, after, final, issued=True, conflict=False, **options):
        work = directory / name
        work.mkdir()
        (work / "before").write_text(before)
        (work / "after").write_text(after)
        (work / "code").write_text(options.get("BEFORE_CODE", "0") + "\n")
        smart_policy = HERE.parent / "storage-policy/storage-smart.sh"
        run = subprocess.run([busybox, "sh", script, smart_policy], cwd=work, capture_output=True, text=True, timeout=5,
                             env=os.environ | options)
        assert run.returncode == 0, (name, run.stderr)
        trace = (work / "trace").read_text().splitlines()
        assert trace[-1] == final and ("command" in trace) == issued, (name, trace)
        assert trace.count("notice warning maintenance-smart-conflict") == int(conflict), (name, trace)
        if final == "status deferred standby":
            assert not (work / "run/active").exists() and (work / "run/smart-before").exists(), (name, trace)
        if issued:
            assert trace.index("intent") < trace.index("command") < trace.index("running"), (name, trace)

    run_case("quick-extended", log(header=EXTENDED), log(PASSED, header=EXTENDED), "result passed")
    for code in ("3", "4", "127"):
        run_case("bbl-veto-" + code, log(), log(PASSED), "status deferred storage_protection",
                 issued=False, BBL_RC=code)
    run_case("quick-legacy", log(), log(PASSED), "parked", ROLE="0")
    run_case("protection-before-command", log(), log(PASSED), "status deferred storage_protection",
             issued=False, PROTECTED="1", admission="overdue")
    run_case("changed-guard-before-command", log(), log(PASSED), "status deferred protection_pending",
             issued=False, TOKEN="replacement", admission="ordinary")
    run_case("stale-protection-before-command", log(), log(PASSED), "status deferred protection_pending",
             issued=False, FRESH="0", admission="ordinary")
    run_case("stale-preferred-before-command", log(), log(PASSED), "status deferred protection_pending",
             issued=False, FRESH="0", admission="preferred")
    run_case("extended-unreadable", log(), log(PASSED), "result passed", EXTENDED_BROKEN="1")
    run_case("after-failed-test", log(FAILED), log(PASSED, FAILED), "result passed", BEFORE_CODE="112")
    run_case("unchanged", log(PASSED), log(PASSED), "result unverified")
    run_case("no-log", "SMART Self-test Log not supported\n", log(PASSED), "result unverified", issued=False)
    run_case("lost-after", log(), "SMART Self-test Log not supported\n", "result unverified")
    run_case("standby-between-reads", log(), "Device is in STANDBY mode, exit(90)\n",
             "status deferred standby", LOG_EXIT="90")
    run_case("late-standby-on-fallback", log(), "Device is in STANDBY_Y mode, exit(90)\n",
             "status deferred standby", EXTENDED_BROKEN="1", AGE="7800", LOG_EXIT="90")
    run_case("suspended-between-reads", log(), log(PASSED), "status deferred standby",
             SUSPEND_AFTER_STATUS="1", AGE="7800")
    run_case("sleep-is-not-standby", log(), "Device is in SLEEP mode, exit(90)\n",
             "result interrupted", AGE="7800", LOG_EXIT="90")
    run_case("unsupported-is-not-standby", log(), "Device is in STANDBY mode, exit(90)\n",
             "result unverified", LOG_EXIT="91")
    run_case("missing-first-pass", log(), log(PASSED), "result unverified", FIRST_MEMBER="missing")
    run_case("failed-first-member", log(), log(PASSED), "result unverified", FIRST_MEMBER="failed")
    run_case("multiple", log(WRONG_TEST), log(PASSED, ABORTED, WRONG_TEST), "result unverified")
    run_case("inserted-in-history", log(WRONG_TEST, ABORTED), log(PASSED, ABORTED, WRONG_TEST), "result unverified")
    run_case("other-type", log(PASSED), log(WRONG_TEST, PASSED), "result unverified")
    run_case("new-format", log(), log(PASSED, header=EXTENDED), "result unverified")
    run_case("partial", log(), log(PASSED).replace("00%", "10%"), "result unverified")
    run_case("drive-error", log(), log(FAILED), "result failed", LOG_EXIT="128", AFTER_CODE="112")
    run_case("host-interrupted", log(PASSED), log(ABORTED, PASSED), "result interrupted", AFTER_CODE="32")
    run_case("active", log(), log(PASSED), "status running", AFTER_CODE="249")
    run_case("late-pass", log(FAILED), log(PASSED, FAILED), "parked", AGE="7800", ROLE="0")
    run_case("late-failure", log(), log(FAILED), "result failed", AGE="7800", AFTER_CODE="112")
    run_case("late-ambiguous", log(PASSED), log(PASSED), "result interrupted", AGE="7800")
    run_case("late-active", log(), log(PASSED), "status running slow_smart", AGE="7800", AFTER_CODE="249")
    run_case("late-long-active", log(), log(WRONG_TEST), "status running slow_smart",
             TEST_TYPE="long", AGE="180000", AFTER_CODE="249")
    run_case("late-inconsistent", log(), log(PASSED), "result unverified", AGE="7800", AFTER_CODE="112", conflict=True)
    run_case("failure-log-after-success", log(), log(FAILED), "result unverified", LOG_EXIT="128", conflict=True)
    run_case("late-failure-log-after-success", log(), log(FAILED), "result unverified",
             AGE="7800", LOG_EXIT="128", conflict=True)
    run_case("interrupted-log-after-success", log(), log(ABORTED), "result unverified")
    run_case("replaced-during-conflict", log(), log(FAILED), "result interrupted",
             AFTER_START="replaced-when-reading", LOG_EXIT="128")
    run_case("late-unconfirmed-intent", log(), log(PASSED), "result interrupted", AGE="7800", AFTER_START="intent")
    run_case("backwards-clock", log(), log(PASSED), "result interrupted", AGE="invalid")
    visible = tuple(WRONG_TEST.replace("1234", str(hour)) for hour in range(1200, 1182, -1))
    run_case("late-short-extended-ring", log(*visible, header=EXTENDED),
             log(PASSED, *visible[:-1], header=EXTENDED), "parked", AGE="7800", ROLE="0")
    run_case("short-standard-ring", log(*visible[:7]), log(PASSED, *visible[:6]), "result passed")
    multi_sector = EXTENDED.replace("(1 sectors)", "(2 sectors)")
    run_case("short-multi-sector-ring", log(*visible[:12], header=multi_sector),
             log(PASSED, *visible[:11], header=multi_sector), "result passed")
    run_case("short-ring-repeated-head", log(*visible[:-1], PASSED, header=EXTENDED),
             log(PASSED, *visible[:-1], header=EXTENDED), "result unverified")
    repeated = (visible[0], visible[0], *visible[2:])
    run_case("short-ring-repeated-anchor", log(*repeated, header=EXTENDED),
             log(PASSED, *repeated[:-1], header=EXTENDED), "result unverified")
    run_case("short-ring-two-new-rows", log(*visible, header=EXTENDED),
             log(PASSED, ABORTED, *visible[:-2], header=EXTENDED), "result unverified")
    run_case("short-ring-one-anchor", log(*visible[:2], header=EXTENDED),
             log(PASSED, visible[0], header=EXTENDED), "result unverified")
    run_case("crash-before-ack", log(), log(PASSED), "result unverified", AFTER_START="intent")
    run_case("missing-baseline", log(), log(PASSED), "result unverified", AFTER_START="removed-baseline")
    run_case("member-changed", log(), log(PASSED), "result unverified", AFTER_START="changed-member")
    run_case("member-replaced-during-log", log(), log(PASSED), "result interrupted", AFTER_START="replaced-when-reading")
    run_case("same-hour-growth", log(PASSED), log(PASSED, PASSED), "result passed")
    run_case("ambiguous-growth", log(ABORTED, ABORTED), log(PASSED, ABORTED, ABORTED), "result unverified")
    periodic = (ABORTED, WRONG_TEST) * 2
    run_case("ambiguous-periodic-growth", log(*periodic), log(PASSED, *periodic), "result unverified")
    unique = (*periodic, FAILED)
    run_case("unique-growth-with-repetitions", log(*unique), log(PASSED, *unique), "result passed")
    for header, limit in ((EXTENDED, 19), (STANDARD, 21), (multi_sector, 25)):
        full = tuple(PASSED.replace("1234", str(1200 - i)) for i in range(limit))
        run_case(f"full-ring-{limit}", log(*full, header=header),
                 log(PASSED, *full[:-1], header=header), "result passed", AGE="7800")
        run_case(f"full-long-{limit}", log(*full, header=header),
                 log(WRONG_TEST, *full[:-1], header=header), "result passed", TEST_TYPE="long", AGE="180000")
        # A second interruption followed by a successful external test can
        # look identical to a single successful test in a repetitive log.
        prior = (ABORTED,) * (limit - 1) + (WRONG_TEST,)
        after = log(PASSED, ABORTED, *prior[:-2], header=header)
        run_case(f"ambiguous-full-{limit}", log(*prior, header=header), after, "result unverified")
        run_case(f"ambiguous-late-full-{limit}", log(*prior, header=header), after,
                 "result interrupted", AGE="7800")
        run_case(f"ambiguous-fill-{limit}", log(*prior[:-1], header=header), after, "result unverified")
    run_case("identical-ring", log(*((PASSED,) * 21)), log(*((PASSED,) * 21)), "result unverified")


def exercise_md(directory, compiler):
    source = directory / "fixture.c"
    source.write_text(r'''
#define poll fixture_poll
#define main installed_main
#include "observe-md.c"
#undef poll
#undef main
#include <assert.h>
#include <stdlib.h>

struct sample { const char *action, *progress, *sectors, *minimum; short action_event; };
static const struct sample *next;
static int descriptors[ATTRIBUTES];
static int until_replaced;
static int control[2];
extern int poll(struct pollfd *, nfds_t, int);

static void set_value(int fd, const char *value)
{
    size_t size = strlen(value);
    assert(ftruncate(fd, 0) == 0 && pwrite(fd, value, size, 0) == (ssize_t)size);
}

int fixture_poll(struct pollfd *fds, nfds_t count, int wait)
{
    if (count == 1) {
        if (fds[0].events == POLLIN)
            return poll(fds, count, wait);
        if (wait > 0) {
            assert(fds[0].fd == descriptors[COMPLETED] && fds[0].events == POLLPRI);
            fds[0].revents = POLLPRI | POLLERR;
            return 1;
        }
        assert(fds[0].events == POLLPRI && wait == 0);
        if (until_replaced && --until_replaced == 0)
            return 1;
        fds[0].revents = 0;
        return 0;
    }
    assert(count == 3 && fds[0].events == POLLPRI && fds[1].events == POLLPRI && fds[2].events == POLLIN && wait > 0);
    assert(next->action && next->progress && next->sectors && next->minimum);
    set_value(descriptors[ACTION], next->action);
    set_value(descriptors[COMPLETED], next->progress);
    set_value(descriptors[MISMATCH], next->sectors);
    set_value(descriptors[MINIMUM], next->minimum);
    fds[0].revents = next->action_event & POLLPRI;
    fds[1].revents = POLLPRI;
    fds[2].revents = next->action_event & POLLIN;
    if (fds[2].revents)
        assert(write(control[1], "1", 1) == 1);
    next++;
    return 1;
}

static bool run(const struct sample *samples, const char *expected)
{
    FILE *inputs[ATTRIBUTES];
    for (size_t i = 0; i < ATTRIBUTES; i++) {
        inputs[i] = (i == ACTION || i == STATE) ? fopen("sync_action", "w+") : tmpfile();
        assert(inputs[i]);
        descriptors[i] = fileno(inputs[i]);
    }
    FILE *output = tmpfile();
    assert(output);
    set_value(descriptors[ACTION], "check\n");
    set_value(descriptors[COMPLETED], "0 / 100\n");
    set_value(descriptors[MINIMUM], "0\n");
    set_value(descriptors[MAXIMUM], "max\n");
    set_value(descriptors[MISMATCH], "0\n");
    set_value(descriptors[LAST], "check\n");
    set_value(descriptors[DEGRADED], "0\n");
    next = samples;
    int md = open(".", O_RDONLY | O_DIRECTORY);
    assert(md >= 0);
    assert(pipe(control) == 0);
    observe(md, descriptors, fileno(output), control[0], 100);
    close(control[0]);
    close(control[1]);
    close(md);
    char result[VALUE_LENGTH] = {0};
    assert(pread(fileno(output), result, sizeof(result) - 1, 0) >= 0);
    assert(strcmp(result, expected) == 0);
    char action[VALUE_LENGTH];
    bool idle = read_value(descriptors[ACTION], action) && strncmp(action, "idle", 4) == 0;
    for (size_t i = 0; i < ATTRIBUTES; i++)
        fclose(inputs[i]);
    fclose(output);
    return idle;
}

static void boundaries(void)
{
    FILE *inputs[ATTRIBUTES];
    for (size_t i = 0; i < ATTRIBUTES; i++) {
        inputs[i] = fopen(names[i], "w+");
        assert(inputs[i]);
        descriptors[i] = fileno(inputs[i]);
    }
    int md = open(".", O_RDONLY | O_DIRECTORY);
    assert(md >= 0);
    set_value(descriptors[MINIMUM], "0\n");
    set_value(descriptors[MAXIMUM], "max\n");
    set_value(descriptors[MISMATCH], "0\n");
    set_value(descriptors[LAST], "check\n");
    set_value(descriptors[DEGRADED], "0\n");
    unsigned long long total;
    // The startup sample must come from the worker. A replacement starting
    // at exactly zero must still fail, even with coalesced sysfs events.
    enum { NORMAL, REPLACED, MISSED_ZERO, NEW_EVENT, HELD_WRITER, READER, CASES };
    for (int attempt = 0; attempt < CASES; attempt++) {
        int writes = watch_writes(descriptors[ACTION]);
        assert(writes >= 0);
        assert(request_action(md, descriptors[ACTION], "check\n", -1));
        if (attempt == REPLACED) {
            assert(request_action(md, descriptors[ACTION], "idle\n", -1));
            assert(request_action(md, descriptors[ACTION], "check\n", -1));
        }
        int writer = -1;
        if (attempt == HELD_WRITER) {
            writer = openat(md, names[ACTION], O_WRONLY);
            assert(writer >= 0);
            set_value(writer, "idle\n");
            set_value(writer, "check\n");
        }
        if (attempt == READER) {
            int reader = openat(md, names[ACTION], O_RDONLY);
            assert(reader >= 0 && equals(reader, "check"));
            close(reader);
        }
        set_value(descriptors[COMPLETED], attempt == MISSED_ZERO ? "40 / 100\n" : "0 / 100\n");
        if (attempt == NEW_EVENT)
            until_replaced = 1;
        assert(worker_started(descriptors, writes, &total) == (attempt == NORMAL || attempt == READER));
        assert(total == 100);
        if (writer >= 0)
            close(writer);
        close(writes);
    }

    set_value(descriptors[ACTION], "idle\n");
    set_value(descriptors[COMPLETED], "none\n");
    set_value(descriptors[MINIMUM], "8\n");
    assert(pipe(control) == 0);
    assert(!restore_minimum(md, descriptors, control[0], 4, 100));
    set_value(descriptors[MISMATCH], "8\n");
    assert(!restore_minimum(md, descriptors, control[0], 8, 100));
    set_value(descriptors[MISMATCH], "0\n");
    set_value(descriptors[DEGRADED], "1\n");
    assert(!restore_minimum(md, descriptors, control[0], 8, 100));
    set_value(descriptors[DEGRADED], "0\n");
    set_value(descriptors[LAST], "repair\n");
    assert(!restore_minimum(md, descriptors, control[0], 8, 100));
    set_value(descriptors[LAST], "check\n");
    until_replaced = 1;
    assert(!restore_minimum(md, descriptors, control[0], 8, 100));
    assert(equals(descriptors[MINIMUM], "8"));
    assert(restore_minimum(md, descriptors, control[0], 8, 100));
    assert(equals(descriptors[MINIMUM], "0"));
    set_value(descriptors[MINIMUM], "8\n");
    // A second queued request and a closed writer both invalidate the stop.
    assert(write(control[1], "1", 1) == 1);
    assert(!restore_minimum(md, descriptors, control[0], 8, 100));
    char byte;
    assert(read(control[0], &byte, 1) == 1);
    close(control[1]);
    assert(!restore_minimum(md, descriptors, control[0], 8, 100));
    assert(equals(descriptors[MINIMUM], "8"));
    close(control[0]);
    close(md);
    for (size_t i = 0; i < ATTRIBUTES; i++)
        fclose(inputs[i]);
}

int main(void)
{
    boundaries();
    const struct sample passed[] = {
        {"check\n", "50 / 100\n", "0\n", "0\n", 0},
        {"check\n", "100 / 100\n", "0\n", "0\n", 0},
        {"idle\n", "none\n", "0\n", "0\n", POLLPRI}, {0}
    };
    run(passed, "passed 0\n");
    const struct sample missed[] = {
        {"check\n", "50 / 100\n", "0\n", "0\n", 0},
        {"idle\n", "none\n", "0\n", "0\n", POLLPRI}, {0}
    };
    run(missed, "");
    const struct sample mismatch[] = {
        {"check\n", "50 / 100\n", "8\n", "0\n", 0},
        {"idle\n", "none\n", "8\n", "0\n", POLLPRI}, {0}
    };
    run(mismatch, "mismatch 8\n");
    const struct sample stale_mismatch[] = {
        {"idle\n", "none\n", "8\n", "0\n", POLLPRI}, {0}
    };
    run(stale_mismatch, "");
    const struct sample restarted[] = {
        {"check\n", "50 / 100\n", "0\n", "0\n", 0},
        {"check\n", "100 / 100\n", "0\n", "0\n", POLLPRI}, {0}
    };
    run(restarted, "");
    const struct sample restarted_before_progress[] = {
        {"check\n", "50 / 100\n", "0\n", "0\n", POLLPRI},
        {"check\n", "100 / 100\n", "0\n", "0\n", 0},
        {"idle\n", "none\n", "0\n", "0\n", POLLPRI}, {0}
    };
    run(restarted_before_progress, "");
    const struct sample cancelled[] = {
        {"check\n", "50 / 100\n", "8\n", "0\n", POLLIN}, {0}
    };
    assert(run(cancelled, "mismatch 8\n"));
    // A replacement can arrive while reopening the pinned MD attribute.
    until_replaced = 3;
    assert(!run(cancelled, ""));
    assert(!until_replaced);
    const struct sample replaced_before_stop[] = {
        {"check\n", "50 / 100\n", "0\n", "0\n", POLLPRI | POLLIN}, {0}
    };
    assert(!run(replaced_before_stop, ""));
    const struct sample replaced_at_zero[] = {
        {"check\n", "0 / 100\n", "0\n", "0\n", POLLPRI | POLLIN}, {0}
    };
    assert(!run(replaced_at_zero, ""));
    const struct sample wrong_action[] = {
        {"repair\n", "50 / 100\n", "0\n", "0\n", POLLIN}, {0}
    };
    assert(!run(wrong_action, ""));
    const struct sample limited[] = {
        {"check\n", "25 / 100\n", "0\n", "25\n", 0}, {0}
    };
    run(limited, "");
    const struct sample replaced[] = {
        {"check\n", "50 / 100\n", "0\n", "0\n", 0},
        {"recover\n", "70 / 100\n", "0\n", "0\n", POLLPRI}, {0}
    };
    run(replaced, "");
    return 0;
}
''')
    binary = directory / "exercise-md"
    subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", HERE,
                    source, "-o", binary], check=True, timeout=30)
    subprocess.run([binary], cwd=directory, check=True, timeout=5)


if __name__ == "__main__":
    busybox = shutil.which("busybox")
    compiler = shutil.which("cc")
    assert busybox and compiler, "BusyBox and a native C compiler are required"
    with tempfile.TemporaryDirectory(prefix="revival-maintenance-observation-") as temp:
        directory = Path(temp)
        exercise_load(directory, busybox)
        exercise_member_probes(busybox)
        exercise_smart(directory, busybox)
        exercise_md(directory, compiler)
    print("PASS load admission, quick and ambiguous ATA results, scoped RAID completion and mismatch evidence")
