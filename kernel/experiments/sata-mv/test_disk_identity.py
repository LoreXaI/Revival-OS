#!/usr/bin/env python3
"""Exercise the r5 scan_members shell function under synthetic renumbering."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile

PIN = "bb7a9812e3003ae1629deac64abb731278b4f8ce9e64920c60ccbfa24c373f10"

# Only host paths, IO helpers and leaf probes are replaced. No real device nodes.
HARNESS = r"""
blocks="$1/blocks"
mountinfo="$1/mountinfo"
volume=$2
first=A
second=B
members="pA:$(printf 'A\n' | digest) pB:$(printf 'B\n' | digest)"
expected_count=2
matching_node() { test -r "$2/dev"; }
read_serial() { cat "$1/test-serial"; }
part_uuid() { cat "$1/test-part"; }
scan_members all || exit 33
printf '%s\n' "$registered_nodes"
"""


def fixture(script, volume, devices, valid):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "blocks").mkdir()
        (base / "mountinfo").write_text("1 2 8:1 / / rw\n")
        expect = {}
        for i, (serial, uuid) in enumerate(devices):
            name = "sd" + chr(97+i)
            disk = base / "devices" / ("usb1" if i == 0 else "platform") / name
            part = disk / (name+"3")
            part.mkdir(parents=True)
            (base / "blocks" / part.name).symlink_to(part)
            if not i:
                (base / "root").symlink_to(part)
            for path, data in ((part/"partition", 3), (part/"size", 2048),
                               (part/"dev", f"8:{i*16+3}"), (disk/"dev", f"8:{i*16}"),
                               (disk/"diskseq", 41+i), (disk/"test-serial", serial),
                               (disk/"test-part", uuid)):
                path.write_text(str(data)+"\n")
            if i and serial in ("A","B"):
                value = serial if volume == "primary" else uuid+":"+sha256((serial+"\n").encode()).hexdigest()
                expect["/dev/"+part.name] = (f"8:{i*16+3}", str(41+i), "2048", value)
        code = script.replace("/sys/devices/", tmp+"/devices/").replace(
            "/sys/dev/block/$system", tmp+"/root").replace(
            "/usr/libexec/revival/storage-layout partuuid", "part_uuid").replace(
            '"/dev/${disk##*/}"', '"$disk"')
        run = subprocess.run(["sh", "-ec", code+HARNESS, "fixture", tmp, volume],
                             capture_output=True, text=True)
        if run.returncode != (0 if valid else 33):
            raise ValueError(f"{volume}: unexpected scan {run.returncode} {run.stderr}")
        if valid:
            result = [line.split() for line in run.stdout.splitlines()]
            if len(result) != 2 or {k:tuple(v) for k,*v in result} != expect:
                raise ValueError("identity or diskseq mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("r5_source", type=Path)
    path = parser.parse_args().r5_source / "buildroot/full-system/storage-layout/storage-raid-common.sh"
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("review harness for this scanner revision")
    script = raw.decode()
    # Root partition deliberately collides with A. USB and system disk must be ignored.
    a,b,x,y = [(i, "p"+i) for i in "ABXY"]
    for volume in ("primary", "secondary"):
        for order in ((a,b), (x,y,b,a), (b,x,a,y), (b,a,x,y)):
            fixture(script, volume, [a,*order], True)
        for order in ((a,x,y), (a,b,a), (x,y)):
            fixture(script, volume, [a,*order], False)
    fixture(script, "secondary", [a,a,b,("Z","pA")], False)
    fixture(script, "primary", [a,a,b,("A","pX")], False)
    print("PASS 16 r5 identity scans with reordered, missing, duplicate and foreign disks")


if __name__ == "__main__":
    main()
