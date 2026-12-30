"""From the candidate root, python3 -B replay.py > results.json.
Set REVIVAL_IDENTIFY_INCLUDE to the directory of the host Jansson headers.
All files constructed in a temporary directory, no access to block devices.
"""

import hashlib
import json
import os
import re
import subprocess as sp
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEAD = "4734d020ddaf403c74d56a5a42178eb82eaf291a"
DASH = "8b29e065118d6c5cbf47646b90be5228896f5d58"


def cmd(*args, **kw):
    return sp.check_output(args, text=True, stderr=sp.STDOUT, **kw).strip()


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


fs = Path("buildroot/full-system")
sl = fs / "storage-layout"
lab = Path("tools/dashboard-191/sata02")
paths = {
    str(fs / p): lines
    for p, lines in {
        "direct-rootfs1/usb-root": "4-41,44-72",
        "direct-rootfs1/maintenance-state": "10-33",
        "usb-release-rescue.c": "291-301,386-418,834-861",
        "storage-layout/S37revival-sata": "12-23",
        "revival-raid-startup": "175-239",
        "storage-layout/storage-raid-boot": "362-389",
        "storage-maintenance/test-scheduler.py": "44-57",
        "revival-raid-read-only": "29-83,181-190",
        "storage-layout/storage-raid-common.sh": "112-148",
        "storage-layout/storage-volumes": "151-178",
        "storage-layout/storage-layout.c": "299-307,390-421,435-456,1121-1125,2046-2096",
        "storage-layout/storage-identify.h": "9-74,142-150",
        "storage-layout/install-storage-layout.sh": "14-27,55-58",
        "storage-policy/storage-topology.sh": "11-51,64-113",
        "storage-maintenance/revival-storage-maintenance": "333-363,768-781",
        "storage-health-native/health.c": "240-302,701-704",
        "revival-storage-health": "758-761,801-825",
    }.items()
}
paths.update(
    {
        "ui/phase4/view-storage-recovery.js": "359-365,458",
        "ui/phase4/storage-identify.js": "59",
        "ui/phase4/settings.js": "2104",
        "recovery/firstboot-qualification/init": "13",
    }
)
for p in (
    sl / "test-display-cache.c",
    sl / "test-identify.c",
    sl / "test-identify.py",
    *sorted(lab.glob("*")),
):
    if p.is_file() and p.suffix in (".md", ".py", ".c"):
        paths[str(p)] = "all"
for path in paths:
    assert Path(path).read_bytes() == sp.check_output(["git", "show", HEAD + ":" + path]), path
tree = cmd("git", "rev-parse", HEAD + ":" + str(lab))
assert tree == cmd("git", "rev-parse", DASH + ":" + str(lab))
rows = cmd(
    "git",
    "grep",
    "-nE",
    r"\bata[1-9][0-9]*\b|\bhost[0-9]+\b|\bsd[a-z][0-9]*\b",
    HEAD,
    "--",
    fs,
    "ui/phase4",
).splitlines()
hits = [
    r.split(":", 1)[1]
    for r in rows
    if not re.search(
        r"test|/docs|\.md|fixture|\.svg|\.patch|example|guest", r.split(":", 2)[1], re.IGNORECASE
    )
]
assert len(hits) == 1 and "QEMU HARDDISK" in hits[0], hits
with tempfile.TemporaryDirectory() as tmp:
    os.environ["TMPDIR"] = tmp
    tmp = Path(tmp)
    flags = [
        "cc",
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-ffunction-sections",
        "-fdata-sections",
        "-Wl,--gc-sections",
        "-DSTORAGE_FDISK",
        "-I" + os.environ["REVIVAL_IDENTIFY_INCLUDE"],
        "-I" + str(sl),
    ]
    test = {}
    test["topology"] = cmd(
        "busybox",
        "sh",
        HERE / "topology.sh",
        (fs / "storage-policy/storage-topology.sh").resolve(),
        cwd=tmp,
    )
    for c, key in [(sl / "test-display-cache.c", "display"), (HERE / "renumber.c", "renumber")]:
        binary = tmp / key
        cmd(*flags, c, "-l:libjansson.so.4", "-lcrypto", "-o", binary)
        work = tmp / (key + "-files")
        work.mkdir()
        test[key] = cmd(*(["fakeroot"] if key == "display" else []), binary, cwd=work)
    test["identify"] = cmd("python3", "-B", sl / "test-identify.py")
    test["pulse"] = cmd("python3", "-B", "test-pulse.py", cwd=lab)
    tests = cmd("python3", "-B", "-m", "unittest", "test_led", cwd=lab)
    assert "Ran 6 tests" in tests and tests.endswith("OK")
    test["led"] = 6
    fixture = cmd("python3", "-B", "test_led.py", cwd=lab)
    test["synthetic_bytes"] = json.loads(cmd("python3", "-B", "led.py", input=fixture, cwd=lab))[
        "read_bytes"
    ]
print(
    json.dumps(
        {
            "candidate": HEAD,
            "dashboard": DASH,
            "sata02_tree": tree,
            "scope": "host fixtures, synthetic only; no physical access",
            "filtered_literals": hits,
            "tests": test,
            "files": {p: {"lines": r, "sha256": sha(p)} for p, r in paths.items()},
        },
        indent=2,
        sort_keys=True,
    )
)
