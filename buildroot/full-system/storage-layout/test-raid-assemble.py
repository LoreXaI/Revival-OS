#!/usr/bin/env python3
"""Check the cold-assembly policy without block devices."""
from pathlib import Path
import runpy
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
REJOIN_FIXTURE = runpy.run_path(str(HERE / "test-raid-rejoin.py"))
EXAMINE = REJOIN_FIXTURE["examine"]
UUID = REJOIN_FIXTURE["UUID"]
COMMON = (HERE / "storage-raid-common.sh").read_text()
DEFS, entry_point, tail = (HERE / "storage-raid-assemble").read_text().rpartition('\nmain "$@"\n')
assert entry_point and not tail
DEFS = DEFS.replace(". /usr/libexec/revival/storage-raid-common.sh", COMMON) + "\n"


def shell(commands, *, args=(), expect=True):
    result = subprocess.run(
        ["sh", "-ec", DEFS + commands, "cold-assembly-fixture", *args],
        text=True, capture_output=True, check=False,
    )
    assert (result.returncode == 0) == expect, (commands, result.stdout, result.stderr)
    return result.stdout.strip()


def enough_members():
    for level, layout, available, count, expect in (
        ("raid1", "", 1, 2, True), ("raid1", "", 1, 4, True), ("raid1", "", 0, 4, False),
        ("raid1", "", 2, 2, False), ("raid5", "left-symmetric", 2, 3, True),
        ("raid5", "left-symmetric", 2, 4, False), ("raid6", "left-symmetric", 2, 4, True),
        ("raid6", "left-symmetric", 1, 4, False), ("raid10", "near=2", 3, 4, True),
        ("raid10", "near=2", 2, 4, False), ("raid10", "far=2", 3, 4, False), ("raid0", "", 3, 4, False),
    ):
        shell('level=$1; layout=$2; available_count=$3; expected_count=$4; enough_members',
              args=(level, layout, str(available), str(count)), expect=expect)


def metadata():
    commands = f"""
fixture=$1
wanted={UUID}; level=raid5; expected_count=3; available_count=2; volume=secondary
blocks="$fixture/blocks"
registered_nodes='/dev/sdb1 8:17 12 196640 known-one
/dev/sdc1 8:33 15 196640 known-two'
mdadm() {{ [ "$1" = --examine ] && cat "$fixture/${{2##*/}}.metadata"; }}
unused_device() {{ [ ! -e "$1/busy" ]; }}
cold_members
[ "$available_nodes" = '/dev/sdb1 /dev/sdc1' ] && [ "$version" = 1.2 ]
"""
    opts = {"level": "raid5", "version": "1.2", "state": "AAA", "layout": "left-symmetric"}
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        blocks = root / "blocks"
        blocks.mkdir()
        for disk, sequence in (("sdb", 12), ("sdc", 15)):
            parent = root / disk
            (parent / disk).mkdir(parents=True)
            (parent / "holders").mkdir()
            (parent / "diskseq").write_text(f"{sequence}\n")
            part = parent / (disk + "1")
            part.mkdir()
            (part / "holders").mkdir()
            (part / "start").write_text("2048\n")
            (blocks / (disk + "1")).symlink_to(part)
        first = root / "sdb1.metadata"
        second = root / "sdc1.metadata"
        first.write_text(EXAMINE(0, **opts) + " Feature Map : 0x0\n")
        good = EXAMINE(1, **opts) + " Feature Map : 0x0\n"
        second.write_text(good)
        shell(commands, args=(temporary,))
        for unsafe in (
            good.replace("State : clean", "State : active"),
            good.replace("0x0", "0x200"),
            good.replace("0x0", "0x400"),
            good.replace("Events : 812", "Events : 811"),
            good.replace("Layout : left-symmetric", "Layout : right-asymmetric"),
            good.replace("State : AAA", "State : AA."),
            good.replace("Device Role : Active device 1", "Device Role : Active device 0"),
            good.replace("196608 sectors", "196640 sectors"),
        ):
            second.write_text(unsafe)
            shell(commands, expect=False, args=(temporary,))
        second.write_text(good)
        (root / "sdc/sdc1/busy").touch()
        shell(commands, expect=False, args=(temporary,))


def pending_replacement():
    commands = f"""
state=$1; volume=primary; wanted={UUID}
private() {{ [ -f "$1" ] && [ ! -L "$1" ]; }}
load_record "${{2:-}}"
"""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / "raid-startup").write_text(
            f"readonly {UUID} fe509652-66cc-4689-a760-a42a65486285 MEMBER-A MEMBER-B\n"
        )
        shell(commands, args=(temporary,))
        (root / "storage-raid-replacement-primary").touch()
        shell(commands, args=(temporary,), expect=False)
        shell(commands, args=(temporary, "replace"))
        (root / "storage-layout-integrity-pending").touch()
        shell(commands, args=(temporary, "replace"), expect=False)


if __name__ == "__main__":
    enough_members()
    metadata()
    pending_replacement()
    print("PASS clean native metadata, role layouts and minimum coverage for degraded assembly")
