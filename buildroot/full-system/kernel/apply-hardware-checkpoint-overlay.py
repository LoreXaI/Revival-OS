#!/usr/bin/env python3
"""Derive an offline ext4 root by applying only the HW1 overlay to the RC6 image."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tarfile
import tempfile

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from architecture.phase4.audit_firstboot import verified_files

RELEASE = "6.12.119-hw1-revival-direct-services"
MODULES = f"lib/modules/{RELEASE}"
THERMAL = "usr/libexec/revival/thermal"
EXTRA = {f"{THERMAL}/{name}" for name in ("qcontrol", "qcontrol-fan.lua", "thermal-checkpoint.sh")}
EXTRA.add("usr/sbin/revival-thermal")


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def debug(image, command):
    return subprocess.check_output(["debugfs", "-R", command, image], text=True, stderr=subprocess.STDOUT)


def overlay_members(overlay):
    seen = set()
    for member in overlay.getmembers():
        name = member.name
        path = Path(name)
        if (name in seen or path.is_absolute() or ".." in path.parts or str(path) != name
                or not re.fullmatch(r"[A-Za-z0-9_.+/-]+", name) or member.uid or member.gid):
            raise ValueError(f"unexpected overlay path: {name}")
        seen.add(name)
        if member.isdir():
            if any(file.startswith(f"{name}/") for file in EXTRA | {f"{MODULES}/modules.dep"}):
                yield member
            elif name.startswith(f"{MODULES}/"):
                yield member
            else:
                raise ValueError(f"unexpected overlay directory: {name}")
        elif member.isfile() and (name.startswith(f"{MODULES}/") or name in EXTRA):
            yield member
        else:
            raise ValueError(f"unexpected overlay payload: {name}")
    if not (EXTRA | {f"{MODULES}/modules.dep"}) <= seen:
        raise ValueError("required runtime payload is missing")


def install(candidate, overlay, work):
    changes = []
    expected = {}
    with tarfile.open(overlay, "r:gz") as archive:
        for member in overlay_members(archive):
            target = f"/{member.name}"
            existing = debug(candidate, f"stat {target}")
            if member.isdir():
                if "Inode:" in existing:
                    permissions = re.search(r"Mode:\s+([0-7]+)", existing)
                    mode = int(permissions[1], 8) if permissions else 0
                    if ("Type: directory" not in existing or mode & 0o500 != 0o500 or mode & 0o022
                            or not re.search(r"User:\s+0\s+Group:\s+0", existing)):
                        raise ValueError(f"existing directory conflicts: {target}")
                else:
                    changes.append(f"mkdir {target}")
                continue
            if "Inode:" in existing:
                raise ValueError(f"refusing to overwrite existing file: {target}")
            payload = archive.extractfile(member).read()
            staged = work / f"file-{len(expected)}"
            staged.write_bytes(payload)
            mode = stat.S_IFREG | member.mode
            changes.extend((f"write {staged} {target}", f"sif {target} mode 0{mode:o}",
                            f"sif {target} uid 0", f"sif {target} gid 0"))
            expected[target] = staged, member.mode
    batch = work / "debugfs-batch"
    batch.write_text("\n".join(changes) + "\n")
    result = subprocess.run(["debugfs", "-w", "-f", batch, candidate], capture_output=True, text=True, check=True)
    if result.stderr.splitlines()[1:]:
        raise RuntimeError(result.stderr)
    returned = work / "readback"
    for target, (staged, mode) in expected.items():
        metadata = debug(candidate, f"stat {target}")
        if f"Mode:  {mode:04o}" not in metadata or not re.search(r"User:\s+0\s+Group:\s+0", metadata):
            raise ValueError(f"readback metadata differs: {target}")
        debug(candidate, f"dump {target} {returned}")
        if returned.read_bytes() != staged.read_bytes():
            raise ValueError(f"readback differs: {target}")
        returned.unlink()
    return len(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rc6-bundle", "overlay", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.overlay.name not in verified_files(args.overlay.parent):
        raise ValueError("overlay missing from the verified checkpoint manifest")
    os.umask(0o077)
    baseline = args.rc6_bundle / "candidate.ext4"
    manifest = json.loads((args.rc6_bundle / "release.json").read_text())
    if not baseline.is_file() or baseline.is_symlink() or digest(baseline) != manifest["images"]["candidate"]:
        raise ValueError("RC6 input differs from the frozen manifest")
    with tempfile.TemporaryDirectory(prefix="hw1-root-", dir=args.output.resolve().parent) as scratch:
        work = Path(scratch)
        candidate = work / "candidate.ext4"
        subprocess.run(["cp", "--sparse=always", "--reflink=auto", baseline, candidate], check=True)
        installed = install(candidate, args.overlay, work)
        subprocess.run(["e2fsck", "-f", "-n", candidate], check=True)
        if digest(baseline) != manifest["images"]["candidate"]:
            raise ValueError("RC6 baseline changed during assembly")
        os.link(candidate, args.output)
    print(f"PASS {installed} overlay files read back; RC6 immutable source SHA256 unchanged")
    print(f"{digest(args.output)}  {args.output.name}")


if __name__ == "__main__":
    main()
