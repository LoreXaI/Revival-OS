#!/usr/bin/env python3
"""Exercise the actual health CLI against two synthetic sysfs roles, no block I/O."""
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent

# Interpose only in this test executable. Switch a synthetic attribute or
# rd0 symlink at the start of the second pass, without wall-clock races.
WRAP = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int __real_openat(int, const char *, int, ...);
int __wrap_openat(int fd, const char *path, int flags, ...)
{
    static unsigned reads;
    if ((flags & (O_CREAT|O_TRUNC|O_WRONLY|O_RDWR))) abort();
    if (!strcmp(path, "bad_blocks") && ++reads == 3 && getenv("SWITCH")) {
        if (rename("next", getenv("SWITCH"))) abort();
    }
    return __real_openat(fd, path, flags);
}
"""


def exercise(work):
    binary = work / "health"
    wrapper = work / "wrap.c"
    wrapper.write_text(WRAP)
    subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
                    "-fsanitize=undefined", "-fno-sanitize-recover=all", HERE / "health.c",
                    wrapper, "-Wl,--wrap=openat", "-o", binary], check=True)

    def set_attr(name, value):
        (work / name).write_bytes(value if isinstance(value, bytes) else value.encode())

    def check(code, status, *, switch=None, affected=0, unknown=0, sectors=(0, 0),
              pending=(0, 0), flags=(0, 0), overlap=0):
        result = subprocess.run([binary, "bbl", work], cwd=work, capture_output=True,
                                text=True, timeout=2, env={"SWITCH": switch} if switch else {})
        assert result.returncode == code and not result.stderr, result
        assert json.loads(result.stdout) == dict(status=status, affected=affected, unknown=unknown,
                                                 sectors=list(sectors), pending=list(pending),
                                                 flags=list(flags), overlap=overlap), result
        assert not switch or not (work / "next").is_symlink() and not (work / "next").exists()

    set_attr("level", "raid1\n")
    set_attr("raid_disks", "2\n")
    for n in range(2):
        member = work / f"dev-test{n}"
        member.mkdir()
        (work / f"rd{n}").symlink_to(member)
        (work / f"node{n}").mkdir()
        (member / "block").symlink_to(work / f"node{n}")
        set_attr(member / "slot", f"{n}\n")
        set_attr(member / "state", "in_sync\n")
        set_attr(member / "bad_blocks", "")
        set_attr(member / "unacknowledged_bad_blocks", "")

    # Legacy arrays may have zero-byte lists without a reserved on-disk log.
    check(0, "clear")
    set_attr("rd0/state", "in_sync,want_replacement\n")
    check(3, "risk", affected=1, flags=(2, 0))
    set_attr("rd0/state", "in_sync\n")
    set_attr("rd0/slot", "1\n")
    check(4, "unknown", unknown=1)
    set_attr("rd0/slot", "0\n")
    for record in ("x 2\n", "1 0\n", "1 -1\n", "0 1", "1 2\n" * 1024, "1 2\n" * 1023 + "42\n",
                   "18446744073709551616 1\n", "18446744073709551615 1\n", b"2 4\0\n"):
        set_attr("rd0/bad_blocks", record)
        check(4, "unknown", unknown=1)
    set_attr("rd0/bad_blocks", "")
    set_attr("next", "66 8\n")
    check(3, "risk", switch="rd0/bad_blocks", affected=1, unknown=1, sectors=(8, 0))
    set_attr("next", "")
    check(3, "risk", switch="rd0/bad_blocks", affected=1, unknown=1, sectors=(8, 0))
    set_attr("rd0/unacknowledged_bad_blocks", "13 7\n")
    check(3, "risk", affected=1, unknown=1, pending=(7, 0))
    set_attr("rd0/unacknowledged_bad_blocks", "")

    # Different physical sectors can designate the same logical sectors.
    # Duplicates, touching spans and the pending subset must not inflate counts.
    set_attr("rd0/bad_blocks", "102 4\n100 4\n106 2\n102 4\n120 8\n")
    set_attr("rd0/unacknowledged_bad_blocks", "102 3\n101 4\n")
    set_attr("rd1/bad_blocks", "116 8\n130 6\n")
    both = dict(affected=3, sectors=(16, 14), pending=(4, 0))
    check(3, "risk", **both, unknown=3)
    set_attr("component_size", "64\n")
    set_attr("reshape_position", "none\n")
    set_attr("rd0/offset", "0\n")
    set_attr("rd1/offset", "16\n")
    check(3, "overlap", **both, overlap=8)
    # Linux MD state_show can set both of these labels merely because
    # unacked sectors exist. Other states still preclude a verified overlap.
    set_attr("rd0/state", "faulty,in_sync,blocked,write_error,want_replacement\n")
    set_attr("rd1/state", "faulty,in_sync,blocked\n")
    set_attr("rd1/unacknowledged_bad_blocks", "116 8\n")
    check(3, "overlap", **dict(both, pending=(4, 8)), flags=(3, 0), overlap=8)
    set_attr("rd1/unacknowledged_bad_blocks", "")
    check(3, "risk", **both, flags=(3, 0), unknown=2)
    set_attr("rd1/state", "in_sync,other\n")
    check(3, "risk", **both, flags=(3, 0), unknown=2)
    set_attr("rd1/state", "in_sync\n")
    set_attr("rd0/state", "in_sync\n")
    set_attr("next", "0\n")
    check(3, "risk", **both, unknown=3, switch="rd1/offset")
    set_attr("rd1/offset", "16\n")
    set_attr("next", "27\n")
    check(3, "risk", **both, unknown=3, switch="reshape_position")
    set_attr("reshape_position", "none\n")
    set_attr("component_size", "63\n")
    check(3, "risk", **both, unknown=1)
    set_attr("component_size", "64\n")
    set_attr("rd0/offset", "101\n")
    check(3, "risk", **both, unknown=1)
    set_attr("rd0/offset", "0\n")
    set_attr("rd1/bad_blocks", "100 8\n")
    check(3, "risk", affected=3, sectors=(16, 8), pending=(4, 0))
    set_attr("rd1/offset", "0\n")
    check(3, "overlap", affected=3, sectors=(16, 8), pending=(4, 0), overlap=8)
    (work / "next").symlink_to(work / "dev-test1")
    check(3, "risk", affected=3, unknown=1, sectors=(16, 8), pending=(4, 0), switch="rd0")
    (work / "rd0").unlink()
    (work / "rd0").symlink_to(work / "dev-test0")
    (work / "next").symlink_to(work / "node1")
    check(3, "risk", affected=3, unknown=1, sectors=(16, 8), pending=(4, 0), switch="rd0/block")
    check(3, "risk", affected=3, unknown=3, sectors=(16, 8), pending=(4, 0))


if __name__ == "__main__":
    assert __debug__
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory))
    print("PASS MD BBL CLI, ranges, pending subset, logical offsets, role and list changes")
