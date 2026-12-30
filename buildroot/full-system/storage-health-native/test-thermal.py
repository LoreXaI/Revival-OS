#!/usr/bin/env python3
"""Replay the existing synthetic RAID tests with only the thermal producer replaced."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

from generate import generate


HERE = Path(__file__).resolve().parent


def prepare(work, replacements, busybox):
    generate(work / "bin")
    for name in ("health-policy.sh", "health-compat.sh"):
        script = work / "bin" / name
        text = script.read_text()
        for old, new in replacements:
            text = text.replace(old, new)
        text = text.replace('smart_minutes=30\nif [ -e "$storage_policy" ]',
                            'smart_minutes=30\nstorage_policy=$W/interval\nif [ -e "$storage_policy" ]')
        script.write_text(text)

    # Complete a block read while CHECK POWER MODE is outstanding. The
    # delegated SMART refresh must keep the original snapshot, and the next
    # invocation must still account for the read.
    timeout = work / "bin/timeout"
    command = timeout.read_text()
    before = 'shift 8\n'
    assert command.count(before) == 1
    timeout.write_text(command.replace(before, before + '''if [ -f "$W/race" ] && [ "$1" = "$W/dev/sdb" ]; then
    echo '12 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0' >"$W/sys/block/sdb/stat"
    rm "$W/race"
fi
'''))

    # Keep the actual lock protocol, power-mode and SMART decisions. Only
    # redirect the fixture inputs, process identity and external tools.
    source = (HERE / "health.c").read_text()
    for old, new in (
        ("/run/", f"{work}/run/"), ("/sys/", f"{work}/sys/"), ("/dev/%s", f"{work}/dev/%s"),
        ("/proc/self/mountinfo", f"{work}/proc/self/mountinfo"), ("/proc/uptime", f"{work}/proc/uptime"),
        ("/usr/libexec/revival/", f"{work}/bin/"), ("/var/lib/revival-state", f"{work}/state"),
        ('"timeout"', f'"{work}/bin/timeout"'), ('"logger"', f'"{work}/bin/logger"'),
        ("system_device[64]", "system_device[PATH_MAX]"), ("dev[64],name", "dev[PATH_MAX],name"),
        ("path[128]", "path[PATH_MAX]"), ("powerfile[128]", "powerfile[PATH_MAX]"),
        ("S_ISBLK", "S_ISREG"), ("geteuid()==0", "geteuid()==getuid()"),
        ("st.st_uid==0", "st.st_uid==getuid()"), ("!st.st_uid", "st.st_uid==getuid()"),
        (f'strncmp(array,"{work}/sys/",5)', f'strncmp(array,"{work}/sys/",{len(str(work)) + 5})'),
        ('LIST("/bin/sh",', f'LIST("{busybox}","sh",'),
        ('execl("/bin/sh","sh",', f'execl("{busybox}","busybox","sh",'),
    ):
        assert old in source, old
        source = source.replace(old, new)
    assert not any(token in source.replace(str(work),"FIXTURE") for token in ('"/dev/', '"timeout"', '/usr/libexec/revival/'))
    fixture = work / "health.c"
    fixture.write_text(source)
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-O1", "-g", "-fsanitize=undefined",
                    "-fno-sanitize-recover=all", "-I", HERE, "-o", work / "native", fixture], check=True)


def main():
    busybox = shutil.which("busybox")
    assert busybox and __debug__
    fixture = HERE.parent / "test-storage-health.py"
    source = fixture.read_text()
    assert sha256(source.encode()).hexdigest() == "911d9e3c874c0b176321ac2cd040c2ed731445491e7a40a30ac05cfd80134d09"
    # This fixture is also pinned by the storage-protection tests. Reuse its
    # synthetic paths and checks without adding dispatch code to the sampler.
    for old, new in (
        ('    for deployed, fixture in (', '    replacements = ('),
        ('    ):\n        assert deployed in source',
         '    )\n    for deployed, fixture in replacements:\n        assert deployed in source'),
        ('    def sample(uptime,', '    prepare(work, replacements, busybox)\n\n    def sample(uptime,'),
        ('[busybox, "sh", script, action],',
         '([work / "native", action] if action == "thermal" else [busybox, "sh", script, action]),'),
        ('    observed_wake = sample(8600)["disks"][0]',
         '    (work / "race").touch()\n    observed_wake = sample(8600, "thermal")["disks"][0]\n'
         '    assert not (work / "race").exists()'),
        ('    write(members[0] / "stat", "12 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\\n")',
         '    assert (members[0] / "stat").read_text().startswith("12 ")'),
    ):
        assert old in source
        source = source.replace(old, new, 1)
    namespace = {"__file__": str(fixture), "__name__": "fixture", "prepare": prepare}
    exec(compile(source, str(fixture), "exec"), namespace)
    with tempfile.TemporaryDirectory() as directory:
        namespace["exercise"](Path(directory), busybox)
        namespace["exercise"](Path(directory) / "wakes", busybox, wakes=True)
        namespace["exercise"](Path(directory) / "residual", busybox, bbl=True)
    namespace["trend_windows"](busybox)
    print("PASS native thermal, shell lifecycle, guarded SMART, cache, storage events and trends")


if __name__ == "__main__":
    main()
