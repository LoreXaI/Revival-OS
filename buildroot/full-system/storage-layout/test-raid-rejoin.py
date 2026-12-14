#!/usr/bin/env python3
"""Exercise original-member and rejoin-plan evidence without real block devices."""
from pathlib import Path
import subprocess
import tempfile


SCRIPT = Path(__file__).with_name("storage-raid-rejoin")
DEFS, entry_point, tail = SCRIPT.read_text().rpartition('\nmain "$@"\n')
assert entry_point and not tail
DEFS = DEFS.replace(". /usr/libexec/revival/storage-raid-common.sh", SCRIPT.with_name("storage-raid-common.sh").read_text()) + "\n"
UUID = "c207d979:ec997241:acc978c3:e5299758"
DEV_UUID = ("a207d979:ec997241:acc978c3:e5299758", "b207d979:ec997241:acc978c3:e5299758")


def examine(role, *, level="raid1", size=196608, event=812, layout="", state="AA",
            version="1.0", offset=0, uuid=UUID):
    return (
        f"        Version : {version}\n"
        f"     Array UUID : {uuid}\n"
        f"     Raid Level : {level}\n"
        f"   Raid Devices : {len(state)}\n"
        f" Avail Dev Size : {size + 32} sectors\n"
        f"  Used Dev Size : {size} sectors\n"
        f"    Data Offset : {offset} sectors\n"
        "          State : clean\n"
        f"    Device UUID : {DEV_UUID[role]}\n"
        "       Checksum : 901dfe38 - correct\n"
        f"         Events : {event}\n"
        f"   Device Role : Active device {role}\n"
        f"    Array State : {state} ('A' == active, '.' == missing, 'R' == replacing)\n"
        + (f"         Layout : {layout}\n     Chunk Size : 64K\n" if layout else "")
    )


def shell(commands, data="", *, expect=True, args=()):
    result = subprocess.run(
        ["sh", "-ec", DEFS + commands, "rejoin-fixture", *args],
        input=data, text=True, capture_output=True, check=False,
    )
    assert (result.returncode == 0) == expect, (commands, result.stdout, result.stderr)
    return result.stdout.strip()


def parser():
    commands = f"wanted={UUID}; version=1.0; level=raid1; expected_count=2; examine_member"
    assert shell(commands, examine(1)).splitlines() == [
        f"1 {DEV_UUID[1]} 812 196608 0", "|",
    ]
    clean = examine(1)
    for conflict in (
        clean.replace("ec997241", "ec997245", 1),
        clean.replace("- correct", "- wrong"),
        clean.replace("Active device 1", "Replacement device 1"),
        clean.replace("Active device 1", "Active device 2"),
        clean.replace(": AA ", ": A. "),
        clean.replace(": AA ", ": AR "),
        clean + " Reshape pos'n : 123\n",
        clean + "  Recovery Offset : 8192 sectors\n",
        clean + "      Events : 812\n",
    ):
        shell(commands, conflict, expect=False)
    assert shell(commands, clean.replace("    Data Offset : 0 sectors\n", "")).endswith("196608 0\n|")
    shell("events_at_most 18446744073709551614 18446744073709551615")
    shell("events_at_most 18446744073709551615 18446744073709551614", expect=False)
    shell("events_at_most 18446744073709551615 18446744073709551615")


def topology():
    commands = f"""
fixture=$1
wanted={UUID}; level=raid1; version=1.0; expected_count=2; component_size=196608
consistency=${{2-bitmap}}
md="$fixture/md"; blocks="$fixture"
registered_nodes='/dev/sdb3 8:19 23 196640 known-one
/dev/sdc3 8:35 25 196640 known-two'
mdadm() {{ [ "$1" = --examine ] && cat "$fixture/${{2##*/}}.metadata"; }}
stable_role() {{ [ "$1" = "$fixture/sdc3" ] && [ "$2" = 1 ]; }}
verify_members
printf '%s %s\n' "$returning" "$returning_role"
"""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        survivor = root / "md/md/dev-sdb3"
        slave = root / "md/slaves/sdb3"
        survivor.mkdir(parents=True)
        slave.mkdir(parents=True)
        (survivor / "slot").write_text("0\n")
        (survivor / "state").write_text("in_sync\n")
        (survivor / "offset").write_text("0\n")
        (root / "sdb3.metadata").write_text(examine(0, event=819, state="A."))
        candidate = root / "sdc3.metadata"
        candidate.write_text(examine(1))
        assert shell(commands, args=(temporary,)) == "/dev/sdc3 1"
        shell(commands, expect=False, args=(temporary, "resync"))
        candidate.write_text(examine(1, event=819))
        assert shell(commands, args=(temporary, "resync")) == "/dev/sdc3 1"
        for metadata in (
            examine(1, event=820),
            examine(1, size=196640),
            examine(1, offset=4096),
            examine(0),
            examine(1).replace(DEV_UUID[1], DEV_UUID[0]),
        ):
            candidate.write_text(metadata)
            shell(commands, expect=False, args=(temporary,))
        candidate.write_text(examine(1))
        (root / "md/md/dev-other").mkdir()
        shell(commands, expect=False, args=(temporary,))


def array_state():
    commands = """
fixture=$1
md="$fixture/md"; array_device=/dev/md0; target=/srv/revival/test
mountinfo="$fixture/mountinfo"; volume=primary
level=raid1; expected_count=2; fs=fe509652-66cc-4689-a760-a42a65486285
blkid() {
    printf '%s: UUID="%s"' "$1" "$fs"
    if [ -n "$type" ]; then printf ' TYPE="%s"' "$type"; fi
    printf '\\n'
}
dumpe2fs() { printf 'Filesystem UUID: %s\\nFilesystem features: has_journal extent\\n' "$fs"; }
type=${2-ext4}
load_array_state
printf '%s %s\\n' "$component_size" "$array_mount"
"""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / "md/md").mkdir(parents=True)
        (root / "mountinfo").touch()
        fields = {
            "dev": "9:0", "diskseq": "12", "ro": "0", "md/level": "raid1",
            "md/raid_disks": "2", "md/degraded": "1", "md/sync_action": "idle",
            "md/reshape_position": "none", "md/resync_start": "none", "md/array_state": "clean",
            "md/metadata_version": "1.0", "md/consistency_policy": "resync", "md/component_size": "98304",
        }
        for field, value in fields.items():
            (root / "md" / field).write_text(value + "\n")
        assert shell(commands, args=(temporary,)) == "196608 offline"
        assert shell(commands, args=(temporary, "")) == "196608 offline"
        shell(commands, expect=False, args=(temporary, "ext2"))
        for field, unsafe in (
            ("md/degraded", "2"), ("md/resync_start", "4096"), ("md/sync_action", "check"),
            ("md/reshape_position", "21504"), ("md/consistency_policy", "journal"),
            ("md/metadata_version", "external:/md126/0"), ("md/raid_disks", "2 (4)"), ("ro", "1"),
        ):
            path = root / "md" / field
            path.write_text(unsafe + "\n")
            shell(commands, expect=False, args=(temporary,))
            path.write_text(fields[field] + "\n")


def native_admission():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        for slot, member_state, expected in (
            ("none", "spare", True), ("1", "spare", True), ("1", "in_sync", True),
            ("0", "in_sync", False), ("none", "faulty", False), ("1", "faulty", False),
        ):
            (root / "slot").write_text(slot + "\n")
            (root / "state").write_text(member_state + "\n")
            shell('accepted_slot "$1" 1', expect=expected, args=(temporary,))
        (root / "slot").write_text("none\n")
        (root / "state").write_text("spare\n")
        shell('''
cat() {
    command cat "$1" || return
    # Finish recovery immediately after the first observed attribute.
    printf '1\\n' >"${1%/*}/slot"
    printf 'in_sync\\n' >"${1%/*}/state"
}
accepted_slot "$1" 1
''', args=(temporary,))


if __name__ == "__main__":
    parser()
    topology()
    array_state()
    native_admission()
    print("PASS known RAID member metadata, events, slots, geometry and active membership")
