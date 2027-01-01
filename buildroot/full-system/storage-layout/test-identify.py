"""Host only. No real paths, block devices, ATA commands or clocks."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
body = dict(revision="b"*64, disk="a"*64, wake=False)
count = 0


def check(scenario, error=None, io=(0, 0, 0), *, status=None, rc=3, **changes):
    global count
    raw = json.dumps({**body, **changes})
    run = subprocess.run([fixture, scenario, "status" if status is not None else "request", raw],
                         capture_output=True, text=True, timeout=2)
    result = ({"error": error} if error else status if status is not None else
              dict(schema=1, revision=body["revision"], disk=body["disk"], port=1))
    assert run.returncode == (rc if error else 0), (scenario, run)
    assert json.loads(run.stdout) == result, (scenario, run)
    assert tuple(map(int, run.stderr.split())) == io, (scenario, run)
    count += 1


with tempfile.TemporaryDirectory() as work:
    fixture = str(Path(work)/"in-memory")
    flags = ["-I"+os.environ["REVIVAL_IDENTIFY_INCLUDE"]] if "REVIVAL_IDENTIFY_INCLUDE" in os.environ else []
    for mask in (None, 1, 3):
        option = [] if mask is None else ["-DREVIVAL_IDENTIFY_PORT_MASK="+str(mask)]
        subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        "-DSTORAGE_FDISK", *option, *flags, str(HERE/"test-identify.c"),
                        "-l:libjansson.so.4", "-o", fixture], check=True)
        imports = subprocess.check_output(["nm", "-u", fixture], text=True)
        assert not re.search(r'\b(?:open(?:at)?|read|pread|ioctl|write|pwrite|flock)(?:64)?@', imports), imports
        if mask is None:
            check("active", status={})
            check("active", "identify_unsupported", rc=4)
        elif mask == 1:
            check("active", status={"identify_ports": [1]})
        else:
            check("active", status={"identify_ports": [1, 2]})
            check("budget", status={"payload": "x"*8000, "disks": [{}, {}]})
            for why in ("absent", "bad_profile", "lcd", "pci", "dt", "bdf", "incomplete"):
                check(why, status={})
                check(why, "identify_unsupported", rc=4)
            check("active", "identify_invalid", rc=2, wake=1)
            check("active", "identify_invalid", rc=2, port=2)
            check("active", "identify_invalid", rc=2, disk="a"*64+"\x00")
            check("active", "identify_changed", revision="1"*64)
            check("active", "identify_changed", disk="1"*64)
            check("active", io=(8, 1, 2))
            check("active", io=(8, 1, 2), wake=True)
            check("cached", "wake_confirmation_required")
            check("sleep", "wake_confirmation_required", (0, 1, 1))
            check("sleep", io=(9, 2, 2), wake=True)
            check("stuck", "identify_power_unknown", (1, 2, 2), rc=4, wake=True)
            check("cooldown", "identify_cooldown")
            check("locked", "identify_busy")
            for why in ("unknown", "ata_error", "untouched", "fault", "nv_down", "nv_up", "idle_a", "idle_b", "idle_c"):
                check(why, "identify_power_unknown", (0, 1, 1), rc=4, wake=True)
            for why in ("degraded", "pending", "hold", "maintenance", "hot", "suspend", "busy"):
                check(why, "identify_interlock")
            for why in ("detached", "duplicate", "wwid"):
                check(why, "identify_changed")
            check("rate_error", "identify_interlock", (0, 1, 2))
            check("late", "identify_io_failed", (0, 1, 2), rc=4)
            check("alert", "identify_interlock", (2, 1, 2))
            check("resync", "identify_interlock", (2, 1, 2))
            check("revoked", "identify_interlock", (1, 1, 2))
            check("swap", "identify_changed", (3, 1, 2))
            for why in ("slow", "short"):
                check(why, "identify_io_failed", (1, 1, 2), rc=4)
print(f"PASS {count} in-memory checks, no block I/O")
