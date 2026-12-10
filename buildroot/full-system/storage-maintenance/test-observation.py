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


def exercise_smart(directory, busybox):
    source = (HERE / "revival-storage-maintenance").read_text()
    native = source[source.index("\nsmart_status() {"):source.index("\nstart_check() {")]
    script = directory / "smart.sh"
    script.write_text("""
set -eu
runtime=$PWD/run
dev=/dev md=/md disk0=/disks/sdb disk1=/disks/sdc
boot=test-boot job=smart-short slot=2026-49 array_id=2 disk_id0=3 disk_id1=4 role=${ROLE:-1}
started=12345678
read_attribute() {
    case "$1" in */sync_action) printf idle;; *) printf active;; esac
}
same_topology() { [ ! -e "$PWD/replaced" ]; }
storage_smart_private() { [ -f "$1" ] && [ ! -L "$1" ]; }
smart_attempt_expired() { return 1; }
save_active() { printf '%s\\n' "$phase" >> "$PWD/trace"; }
finish() { printf 'result %s\\n' "$1" >> "$PWD/trace"; }
publish() { printf 'status %s\\n' "$1" >> "$PWD/trace"; }
park_smart() { printf 'parked\\n' >> "$PWD/trace"; }
storage_smart() {
    case "$1" in
        -H)
            [ "$2" = -c ]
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
            [ "$2" = short ]
            : > "$PWD/issued"
            printf 'command\\n' >> "$PWD/trace"
            printf 'Testing has begun.\\n'
            ;;
        *) return 2 ;;
    esac
}
""" + native + """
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

    def run_case(name, before, after, final, issued=True, **options):
        work = directory / name
        work.mkdir()
        (work / "before").write_text(before)
        (work / "after").write_text(after)
        (work / "code").write_text(options.get("BEFORE_CODE", "0") + "\n")
        run = subprocess.run([busybox, "sh", script], cwd=work, capture_output=True, text=True, timeout=5,
                             env=os.environ | options)
        assert run.returncode == 0, (name, run.stderr)
        trace = (work / "trace").read_text().splitlines()
        assert trace[-1] == final and ("command" in trace) == issued, (name, trace)
        if issued:
            assert trace.index("intent") < trace.index("command") < trace.index("running"), (name, trace)

    run_case("quick-extended", log(header=EXTENDED), log(PASSED, header=EXTENDED), "result passed")
    run_case("quick-legacy", log(), log(PASSED), "parked", ROLE="0")
    run_case("extended-unreadable", log(), log(PASSED), "result passed", EXTENDED_BROKEN="1")
    run_case("after-failed-test", log(FAILED), log(PASSED, FAILED), "result passed", BEFORE_CODE="112")
    run_case("unchanged", log(PASSED), log(PASSED), "result unverified")
    run_case("no-log", "SMART Self-test Log not supported\n", log(PASSED), "result unverified", issued=False)
    run_case("lost-after", log(), "SMART Self-test Log not supported\n", "result unverified")
    run_case("multiple", log(WRONG_TEST), log(PASSED, ABORTED, WRONG_TEST), "result unverified")
    run_case("inserted-in-history", log(WRONG_TEST, ABORTED), log(PASSED, ABORTED, WRONG_TEST), "result unverified")
    run_case("other-type", log(PASSED), log(WRONG_TEST, PASSED), "result unverified")
    run_case("new-format", log(), log(PASSED, header=EXTENDED), "result unverified")
    run_case("partial", log(), log(PASSED).replace("00%", "10%"), "result unverified")
    run_case("drive-error", log(), log(FAILED), "result failed", LOG_EXIT="128", AFTER_CODE="112")
    run_case("host-interrupted", log(PASSED), log(ABORTED, PASSED), "result interrupted", AFTER_CODE="32")
    run_case("active", log(), log(PASSED), "status running", AFTER_CODE="249")
    run_case("crash-before-ack", log(), log(PASSED), "result unverified", AFTER_START="intent")
    run_case("missing-baseline", log(), log(PASSED), "result unverified", AFTER_START="removed-baseline")
    run_case("member-changed", log(), log(PASSED), "result unverified", AFTER_START="changed-member")
    run_case("member-replaced-during-log", log(), log(PASSED), "result interrupted", AFTER_START="replaced-when-reading")
    full = tuple(row.replace("1234", str(hour)) for hour, row in enumerate((PASSED,) * 21, 1000))
    run_case("legacy-ring", log(*full), log(PASSED, *full[:-1]), "result passed")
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

static void set_value(int fd, const char *value)
{
    size_t size = strlen(value);
    assert(ftruncate(fd, 0) == 0 && pwrite(fd, value, size, 0) == (ssize_t)size);
}

int fixture_poll(struct pollfd *fds, nfds_t count, int wait)
{
    if (count == 1) {
        assert(fds[0].events == POLLPRI && wait == 0);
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
    next++;
    return 1;
}

static bool run(const struct sample *samples, const char *expected)
{
    FILE *inputs[ATTRIBUTES];
    for (size_t i = 0; i < ATTRIBUTES; i++) {
        inputs[i] = tmpfile();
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
    observe(descriptors, fileno(output), -1);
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

int main(void)
{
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
    const struct sample replaced_before_stop[] = {
        {"check\n", "50 / 100\n", "0\n", "0\n", POLLPRI | POLLIN}, {0}
    };
    assert(!run(replaced_before_stop, ""));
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
    subprocess.run([binary], check=True, timeout=5)


if __name__ == "__main__":
    busybox = shutil.which("busybox")
    compiler = shutil.which("cc")
    assert busybox and compiler, "BusyBox and a native C compiler are required"
    with tempfile.TemporaryDirectory(prefix="revival-maintenance-observation-") as temp:
        directory = Path(temp)
        exercise_smart(directory, busybox)
        exercise_md(directory, compiler)
    print("PASS quick and ambiguous ATA results, scoped RAID completion and mismatch evidence")
