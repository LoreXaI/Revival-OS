#!/usr/bin/env python3
"""Exercise cold admission and interrupted transitions on synthetic records."""
from pathlib import Path
import runpy
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
REJOIN = runpy.run_path(str(HERE / "test-raid-rejoin.py"))
EXAMINE, ARRAY = REJOIN["examine"], REJOIN["UUID"]
COMMON = (HERE / "storage-raid-common.sh").read_text()
CODE, ENTRY, TAIL = (HERE / "storage-raid-boot").read_text().rpartition('\nmain "$@"\n')
assert ENTRY and not TAIL
CODE = CODE.replace(". /usr/libexec/revival/storage-raid-common.sh", COMMON)
CODE = CODE.replace('/sbin/dumpe2fs -h "$1"', 'cat "$fixture/header"')
FS = "bb345678-1234-1234-1234-123456789012"
BOOT = "aa345678-1234-1234-1234-123456789012"
PREVIOUS = "cc345678-1234-1234-1234-123456789012"


def run(root, body, valid=True, shell="sh", code=CODE):
    args = ["busybox", "sh"] if shell == "busybox" else ["sh"]
    script = code + f"""
fixture=$1
wanted={ARRAY}
fs={FS}
volume=primary
boot={BOOT}
pending=$fixture/pending
status=$fixture/status
stable={'a' * 64}
md=$fixture
array_device=$fixture/test
private() {{ [ -f "$1" ] && [ ! -L "$1" ]; }}
mdadm() {{ [ "$1" = --examine ] && cat "$fixture/${{2##*/}}"; }}
mdadm_writable() {{ echo "$1" >>"$fixture/actions"; }}
""" + body
    result = subprocess.run([*args, "-ec", script, "recovery-fixture", str(root)],
                            capture_output=True, text=True, timeout=5)
    assert (result.returncode == 0) == valid, (body, result.stdout, result.stderr)
    return result.stdout.strip()


def metadata(root):
    for level, count, layout in (("raid1", 2, ""), ("raid1", 3, ""), ("raid1", 4, ""),
                                 ("raid10", 4, "near=2"), ("raid5", 3, "left-symmetric"),
                                 ("raid5", 4, "left-symmetric"), ("raid6", 4, "left-symmetric"),
                                 ("raid0", 2, "original"), ("raid0", 3, "original"), ("raid0", 4, "original")):
        inventory = []
        for role in range(count):
            name = "sd" + "bcde"[role] + "1"
            inventory.append(f"/dev/{name} 8:{16*role+17} {10+role} 196640 id{role}")
            data = EXAMINE(role % 2, version="1.2", level=level, layout=layout, state="A"*count,
                           event=18446744073709551614)
            data = data.replace(f"Active device {role % 2}", f"Active device {role}")
            data = data.replace(REJOIN["DEV_UUID"][role % 2], f"{role}207d979:ec997241:acc978c3:e5299758")
            data += " Feature Map : 0x1000\n" if level == "raid0" else " Feature Map : 0x0\n"
            if level != "raid0":
                data = data.replace("State : clean", "State : active")
            (root / name).write_text(data)
        command = f"""level={level}; expected_count={count}; action=preflight; volume=secondary
registered_nodes='{chr(10).join(inventory)}'
scan_members() {{ [ "$1" = all ]; }}
members_snapshot
"""
        for shell in ("sh", "busybox"):
            run(root, command, shell=shell)
        path = root / "sdc1"
        good = path.read_text()
        for old, new in (("Active device 1", "Active device 0"), ("1207d979", "0207d979"),
                         ("18446744073709551614", "18446744073709551615"), ("901dfe38 - correct", "0 - wrong"),
                         ("Array State : AA", "Array State : A."), (" : 1.2", " : 1.1"),
                         ("Feature Map : 0x", "Feature Map : 0x400"), ("196608 sectors", "396608 sectors"),
                         ("Offset : 0 sectors", "Offset : 96 sectors"),
                         ("Array UUID : c207d979", "Array UUID : d207d979")):
            assert old in good
            path.write_text(good.replace(old, new))
            run(root, command, False)
        if level != "raid0":
            for old, new in (("196608 sectors", "196510 sectors"), ("State : active", "State : clean")):
                path.write_text(good.replace(old, new))
                run(root, command, False)
        if layout:
            path.write_text(good.replace(layout, "unsupported"))
            run(root, command, False)
    print("PASS 10 geometries, roles, duplicate IDs, 64-bit events, checksums, missing roles, offsets and state")


def parity(root):
    # Incomplete parity must not activate even with a correctly matching UUID.
    md = root / "parity/md"
    md.mkdir(parents=True)
    (md / "reshape_position").write_text("none\n")
    (md / "degraded").write_text("1\n")
    (md / "array_state").write_text("readonly\n")
    for level in ("raid5", "raid6"):
        run(root, f"level={level}; md=$fixture/parity; advance", False)
        assert (root / "status").read_text() == "topology\n" and not (root / "actions").exists()
    print("PASS degraded parity cannot enter native resync or replay")


def journal(root):
    header = f"""Filesystem UUID: {FS}
Filesystem state: clean
Filesystem features: extent has_journal needs_recovery
"""
    path = root / "header"
    path.write_text(header)
    assert run(root, "filesystem test") == "replay"
    for old, new in ((FS, BOOT), ("state: clean", "state: not clean"), ("has_journal", "ext_attr"),
                     ("needs_recovery", "needs_recovery\nFS Error count: 1"),
                     ("extent", "ext_attr"), ("needs_recovery", "needs_recovery\nJournal device: 1")):
        path.write_text(header.replace(old, new))
        run(root, "filesystem test", False)
    path.write_text(header)
    marker = root / "pending"
    command = 'level=raid1; version=1.2; verify_pending'
    for text, accept in ((f"{PREVIOUS} {ARRAY} {FS}", True), (f"{BOOT} {ARRAY} {FS}", False),
                         (f"{PREVIOUS} {ARRAY} {BOOT}", False), (f"{PREVIOUS} {ARRAY} {FS}\nextra", False),
                         (f"boot-v1 {PREVIOUS} " + "a"*64, True), (f"boot-v1 {PREVIOUS} " + "b"*64, False),
                         (f"failed {PREVIOUS} " + "a"*64, False), (f"boot-v1 {BOOT} " + "a"*64, False)):
        marker.write_text(text + "\n")
        run(root, command, accept)
    path.write_text(header.replace(" needs_recovery", ""))
    run(root, command)
    run(root, f'volume=secondary; echo "{PREVIOUS} {ARRAY} {FS}" >"$pending"; {command}', False)
    print("PASS ext4 UUID, internal journal, error count, legacy upgrade, foreign and same-boot replay markers")


def transitions(root):
    (root / "md").mkdir()
    (root / "md/array_state").write_text("active\n")
    actions = root / "actions"
    commands = """
registry=bound
registry_fingerprint=bound
array_sequence=37
topology() { operation=resync; checkpoint=0; }
load_record() { return 0; }
authorized() { return 0; }
ready() { return 0; }
members_snapshot() { exit 11; }
"""
    run(root, commands + "advance")
    assert (root / "status").read_text() == "resync generation 37\n" and not actions.exists()
    for gate in ("load_record", "authorized"):
        run(root, commands + gate + "() { return 1; }; advance", False)
        assert actions.read_text() == "--readonly\n"
        assert (root / "status").read_text() == "readonly\n"
        actions.unlink()
    run(root, commands + "topology() { return 1; }; advance", False)
    assert not actions.exists()
    print("PASS active resync uses cached state, revoked write policy and holds request readonly")


def services(root):
    helpers = HERE.parent / "service-recovery.sh"
    service = root / "S53revival-rtorrent"
    service.write_text('#!/bin/sh\necho "$1" >>"${0%/*}/client"\n')
    service.chmod(0o700)
    gate = root / "gate"
    body = f"""
runtime=$fixture
guard=$fixture/gate
echo current >$fixture/proof
. {helpers}
recovery_arm "$(digest <$fixture/proof)"
echo S53revival-rtorrent >$runtime/services
resume_services
"""
    code = (CODE.replace("/run/revival-raid-write.owner", "$fixture/proof")
            .replace('/usr/sbin/revival-storage-health-c bbl "$md/md"', 'test ! -e "$fixture/bbl-veto"')
            .replace("/etc/init.d/$service", "$fixture/$service")
            .replace("/usr/lib/revival/storage-protection.sh", "$fixture/gate")
            .replace("/usr/lib/revival/service-recovery.sh", str(helpers)))
    guard = ("storage_guard() { protect_fresh=1 protect_shutdown=0 protect_token=current protect_p2p=$BIT; }\n"
             "storage_guard_same() { [ \"$1\" = current ]; }\n")
    gate.write_text(guard.replace("$BIT", "1"))
    run(root, body, code=code)
    assert not (root / "client").exists() and (root / "services").exists()
    gate.write_text(guard.replace("$BIT", "0"))
    (root / "bbl-veto").touch()
    run(root, "runtime=$fixture; resume_services", code=code)
    assert not (root / "client").exists() and (root / "services").exists()
    (root / "bbl-veto").unlink()
    run(root, "runtime=$fixture; resume_services", code=code)
    assert (root / "client").read_text() == "start\n" and not (root / "services").exists()
    print("PASS protected P2P waits without exhausting retries and resumes once")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temporary:
        fixture = Path(temporary)
        metadata(fixture)
        parity(fixture)
        journal(fixture)
        transitions(fixture)
        services(fixture)
