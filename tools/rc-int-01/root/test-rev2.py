"""Refuse stale pins before QEMU or SWU planning. Requires offline lab inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import os
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def reject(cmd, marker, env=None):
    run = sp.run(cmd, capture_output=True, env=env, text=True, timeout=30)
    if run.returncode <= 0 or marker not in run.stderr:
        raise ValueError(f"unexpected result for {cmd[0]} ({run.returncode})")


def check_guest(lab, out, pin, target):
    receipt = out / "rescue-rev2/S1"
    if (receipt / "SHA256SUMS").read_text().splitlines() != [
            f"{pin}  incumbent.ext4", f"{target}  candidate.ext4"] or pin == target:
        raise ValueError("unexpected guest images")
    paths = [receipt / name for name in ("console.log", "verdict.log", "rescue-r4.py")]
    paths += [out / "adapter/tools/async-tx-dma/md/rescue-r4.patch",
              HERE.parents[2] / "buildroot/full-system/test-usb-release-rescue-qemu.py",
              lab / "update-tests/qemu/arch/arm/boot/zImage",
              lab / "update-tests/runtime/usb-release-rescue.arm"]
    proofs = (receipt / "inputs.sha256").read_text().splitlines()
    if sorted(proofs) != sorted(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in paths):
        raise ValueError("guest evidence changed")
    verdict = (receipt / "verdict.log").read_text()
    if ("PASS exact release images installed and rolled back" not in verdict or
            "PASS SWUpdate prepare and authenticated Samba format" not in verdict):
        raise ValueError("incomplete guest verdict")
    console = (receipt / "console.log").read_text()
    for marker, count in (("RSA signature failed", 1), ("PASS p1 readback", 2),
                          ("REVIVAL_SAMBA_FORMATS 2 2", 2),
                          (f"REVIVAL_IMAGES 6.12.119 {target} {pin}", 4)):
        if console.count(marker) != count:
            raise ValueError(f"unexpected guest count for {marker}")
    print("PASS S1 rev2 incumbent, exact target, prepare, install and rollback verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    parser.add_argument("--guest", nargs=2, metavar=("OUT", "NEW_SHA256"))
    args = parser.parse_args()
    lab = args.lab.resolve(strict=True)
    bank = lab / "rc-int-01-v2/a"
    old = bank / "roots-v2/S1.ext4"
    alternate = bank / "roots-v2/S0.ext4"
    pin, name = (HERE / "s1-rev2.sha256").read_text().split()
    report = json.loads((HERE.parent / "qualification/core-report.json").read_text())
    if name != old.name or pin != report["roots"]["S1"]["root_sha256"]:
        raise ValueError("incumbent pin differs from G2")
    if args.guest:
        return check_guest(lab, Path(args.guest[0]), pin, args.guest[1])
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        planner = [sys.executable, "-B", HERE / "usb-plan.py", "--from-rev2"]
        disk = bank / "usb-S1-v2/after.raw"
        output = work / "plans"
        reject([*planner, pin, disk, old, old, output], "distinct SHA256 pins")
        reject([*planner, "0" * 64, disk, old, alternate, output], "replacement image digest mismatch")
        if (output / "after.raw").exists() or list(output.rglob("plan.json")):
            raise ValueError("mismatched input left a usable output")

        profile = HERE.parent / "qualification/profile.sh"
        recipe = work / "adapter/tools/async-tx-dma/md"
        recipe.mkdir(parents=True)
        # Never launch a guest during rejection tests.
        sentinel = recipe / "rescue.sh"
        sentinel.write_text("exit 0\n")
        (recipe / "files.sha256").write_bytes(sp.check_output(["sha256sum", "rescue.sh"], cwd=recipe))
        env = dict(os.environ, ROOTS=str(old.parent))
        cmd = ["bash", profile, lab, work, "S1", "rescue-rev2"]
        reject([*cmd, pin, old], "identical root", env)
        reject([*cmd, "0" * 64, old], "target digest mismatch", env)
        with (bank / "roots/S1.ext4").open("rb") as source:
            alternate_pin = hashlib.file_digest(source, "sha256").hexdigest()
        reject([*cmd, alternate_pin, alternate], "incumbent digest mismatch",
               dict(env, ROOTS=str(bank / "roots")))
        if (work / "rescue-rev2").exists():
            raise ValueError("invalid guest started")
    print("PASS identical replacement and stale SHA refused for planner and rescue")


if __name__ == "__main__":
    main()
