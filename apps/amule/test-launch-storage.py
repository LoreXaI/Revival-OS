#!/usr/bin/env python3
"""Exercise the aMule launch checks with real ash and disposable storage receipts."""

import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
READER = HERE.parents[1] / "buildroot/full-system/storage-protection/storage-protection.sh"
HISTORY = (1, 2, 3, 4, 5)
CLEAR = (0, 0, 0, 0, 0)
BLOCKED = 41


class Fixture:
    def __init__(self, path):
        self.path = path
        reader = READER.read_text().replace("/run/revival-storage-protection", ".")
        reader = reader.replace("/proc/uptime", "./now")
        reader = reader.replace("0:0:1:644", f"{os.geteuid()}:{os.getegid()}:1:644")
        (path / "reader").write_text(reader)
        (path / ".version").write_text("3.2.7\n")
        self.clock(100)
        source = (HERE / "revival-amule").read_text()
        # Source function definitions only. The privileged command entry is excluded.
        self.functions = "\n".join(re.findall(r"(?ms)^[a-z][a-z0-9_]*\(\) \{\n.*?^\}\n", source))
        for original, substitute in (
            ("/usr/lib/revival/storage-protection.sh", "./reader"),
            ("/usr/sbin/revival-apps materialize amule", "materialize"),
            ("/run/revival-storage-protection", "."),
        ):
            self.functions = self.functions.replace(original, substitute)

    def clock(self, seconds):
        (self.path / "now").write_text(f"{seconds}.00 0.00\n")

    def receipt(self, revision=10, stamp=100, bits=CLEAR, history=HISTORY, prefix=""):
        gate = self.path / (prefix + "gate")
        proof = self.path / (prefix + "gate-proof")
        new_gate = gate.with_suffix(".new")
        new_proof = proof.with_suffix(".new")
        new_gate.write_text("v1 " + " ".join(map(str, (stamp, *bits))) + "\n")
        original = "v1 " + " ".join(map(str, (revision, new_gate.stat().st_ino, stamp, *bits, *history)))
        new_proof.write_text(original + "\n")
        for staged, target in ((new_gate, gate), (new_proof, proof)):
            staged.chmod(0o644)
            staged.replace(target)
        return original

    def check(self, name, body, *args, expected=0):
        shell = self.functions + "\n. ./reader\n" + body
        result = subprocess.run(["busybox", "sh", "-euc", shell, name, *args], cwd=self.path,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
        assert result.returncode == expected, (name, result.returncode, result.stdout, result.stderr)

    def permit(self, name, token, permitted=True):
        # Use a distinct exit status to distinguish a rejected decision from a shell error.
        self.check(name, 'amule_launch_guard "$1" || exit 41', token, expected=0 if permitted else BLOCKED)

    def rejected(self, token, reason):
        self.check(reason, 'if amule_launch_guard "$1"; then exit 42; fi; test "$amule_gate_reason" = "$2"',
                   token, reason)


def decision_cases(fixture):
    original = fixture.receipt()
    fixture.permit("identical current receipt", original)
    fixture.receipt(revision=11)
    fixture.permit("new healthy revision with same stamp", original)
    fixture.clock(101)
    fixture.receipt(revision=12, stamp=101)
    fixture.permit("new healthy revision with higher stamp", original)
    for revision, stamp in ((10, 100), (9, 100), (11, 99)):
        fixture.receipt(revision, stamp)
        fixture.permit(f"same revision replacement or regression {revision}/{stamp}", original, False)

    for i in range(len(HISTORY)):
        bits, history = list(CLEAR), list(HISTORY)
        bits[i] = 1
        history[i] = 11
        fixture.receipt(revision=11, bits=bits, history=history)
        fixture.rejected(original, "policy_blocked" if i == 0 else "admission_changed")
        fixture.receipt(revision=12, history=history)
        fixture.rejected(original, "admission_changed")

    fixture.receipt(revision=11)
    fields = original.split(" ")
    for invalid in ("", "v2 " + original[3:], original + " extra", " " + original, original + " ",
                    original.replace("v1 10 ", "v1 010 ", 1), original.replace(" ", "  ", 1),
                    " ".join([*fields[:2], "0", *fields[3:]]),
                    " ".join([*fields[:4], "1", *fields[5:]])):
        fixture.permit("original must be canonical and admissible", invalid, False)

    for name in ("pending", "overflow"):
        blocker = fixture.path / name
        blocker.touch()
        fixture.rejected(original, "publication_pending")
        blocker.unlink()
    fixture.clock(431)
    fixture.rejected(original, "receipt_unavailable")
    fixture.clock(101)
    (fixture.path / "gate").write_text("v1 99 0 0 0 0 0\n")
    fixture.permit("mismatched gate and proof", original, False)


def start_cases(fixture):
    shell = r'''
enabled=true
power_lock=power.lock
runtime=.
amule_payload=.
validated_settings() { :; }
core_alive() { return 1; }
owned_worker() { return 1; }
jail_mounted() { return 1; }
active_version() { echo 3.2.7; }
raid_ready() { :; }
ready() { :; }
proc_start() { echo 1; }
nohup() { touch launched; }
fail() { [ "$2" = storage_protection_active ] && exit 41; exit 42; }
materialize() {
    if [ -f mid-gate ]; then
        mv mid-gate gate
        mv mid-gate-proof gate-proof
        storage_guard && [ "$protect_p2p" = 1 ] || exit 43
    fi
    mv next-gate gate
    mv next-gate-proof gate-proof
}
start
wait
'''
    launched = fixture.path / "launched"
    for allowed in (True, False):
        fixture.receipt()
        history = HISTORY if allowed else (11, *HISTORY[1:])
        if not allowed:
            fixture.receipt(revision=11, bits=(1, *CLEAR[1:]), history=history, prefix="mid-")
        fixture.receipt(revision=12, history=history, prefix="next-")
        fixture.check("start after gate replacement in materialization", shell,
                      expected=0 if allowed else BLOCKED)
        assert launched.exists() == allowed
        launched.unlink(missing_ok=True)


def worker_cases(path):
    shell = r'''
enabled=true
service_lock=service.lock
runtime=.
amule_payload=.
jail=jail
enter=fixture_enter
amule_port_ec=14712
runtime_ok() { :; }
active_version() { echo 3.2.7; }
jail_mounted() { return 1; }
validated_settings() { :; }
raid_ready() { :; }
amule_address() { echo 192.0.2.2; }
amule_ports() { :; }
prepare_jail() { touch prepared; mkdir "$jail"; raid_snapshot=fixture; }
ro_bind() { :; }
fixture_enter() {
    case "$1" in
        configure) : ;;
        amuleapi) cat >/dev/null; mv next-gate gate; mv next-gate-proof gate-proof ;;
        amuled) touch launched ;;
        *) exit 43 ;;
    esac
}
proc_start() { echo 1; }
local_listener() { :; }
start_api() { wait "$core"; exit 0; }
cleanup_worker() { :; }
fail() { [ "$2" = storage_protection_active ] && exit 41; exit 42; }
worker 3.2.7 "$1"
'''
    for stage in ("healthy", "during-setup", "before-setup"):
        root = path / stage
        root.mkdir()
        fixture = Fixture(root)
        (root / "bin").mkdir()
        for binary in ("amuled", "amuleapi"):
            (root / "bin" / binary).touch(mode=0o700)
        original = fixture.receipt()
        changed = (11, *HISTORY[1:])
        clean = stage == "healthy"
        prepared = stage != "before-setup"
        fixture.receipt(revision=12, history=HISTORY if prepared else changed)
        fixture.receipt(revision=13, history=HISTORY if clean else changed, prefix="next-")
        fixture.check(stage, shell, original, expected=0 if clean else BLOCKED)
        assert (root / "prepared").exists() == prepared
        assert (root / "launched").exists() == clean


def main():
    with TemporaryDirectory(prefix="revival-amule-launch-") as temporary:
        fixture = Fixture(Path(temporary))
        decision_cases(fixture)
        start_cases(fixture)
        worker_cases(Path(temporary))
    print("PASS aMule launch receipt, healthy renewal, intervening revocation and dispatch")


if __name__ == "__main__":
    main()
