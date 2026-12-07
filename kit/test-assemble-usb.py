#!/usr/bin/env python3
"""Exercise offline USB assembly with synthetic ext4 roots and no devices."""

import hashlib
import json
import os
from pathlib import Path
import runpy
import stat
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
ASSEMBLE = HERE / "assemble-usb.py"
PLAN = HERE.parent / "buildroot/full-system/usb-release-update.py"
MIB = 1 << 20
ROOT_UUID = "609ae0b0-1a24-4a56-bba1-044999820184"
STATE_UUID = "69cc1917-d80e-4e52-8c6b-9a707061ce45"
KERNEL = "6.12.119-revival-fixture"
ALTERNATE = "6.12.119-revival-alternate"


def run(*arguments, **kwargs):
    result = subprocess.run(arguments, text=True, capture_output=True, **kwargs)
    assert result.returncode == 0, (arguments, result.stderr)
    return result.stdout


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def root_fixture(work, name, policy, releases, filesystem_bytes=128 * MIB):
    tree = work / name
    state = tree / "etc/revival/state-uuid"
    state.parent.mkdir(parents=True)
    state.write_text(policy)
    state.chmod(0o644)
    (tree / "var/lib/revival-state").mkdir(parents=True)
    for release in releases:
        index = tree / "lib/modules" / release / "modules.dep"
        index.parent.mkdir(parents=True)
        index.write_text("kernel/fixture.ko:\n")
    image = work / f"{name}.ext4"
    with image.open("xb") as stream:
        stream.truncate(filesystem_bytes)
    run("mke2fs", "-q", "-F", "-t", "ext4", "-U", ROOT_UUID, "-d", tree, image)
    for field in ("uid", "gid"):
        run("debugfs", "-w", "-R", f"set_inode_field /etc/revival/state-uuid {field} 0", image)
    return image


def rejected(work, image, target, reason, *options):
    before = set(work.iterdir())
    result = subprocess.run((sys.executable, ASSEMBLE, image, target, *options), text=True, capture_output=True,
                            timeout=20)
    assert result.returncode == 1 and reason in result.stderr, result
    assert set(work.iterdir()) == before, "failed assembly published a partial result"


def verify(work, image, target, disk_bytes, release):
    metadata = json.loads((target / "assembly.json").read_text())
    disk = target / "usb.img"
    state = target / "state.ext4"
    assert stat.S_IMODE(target.stat().st_mode) == 0o700
    assert set(target.iterdir()) == {disk, state, target / "assembly.json"}
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 and path.stat().st_nlink == 1 for path in target.iterdir())
    assert disk.stat().st_size == disk_bytes and state.stat().st_size == 256 * MIB
    assert metadata["kernel_release"] == release
    assert metadata["root_uuid"] == ROOT_UUID and metadata["state_uuid"] == STATE_UUID
    assert metadata["sha256"] == {"root.ext4": sha(image), "state.ext4": sha(state), "usb.img": sha(disk)}
    assert run("blkid", "-p", "-s", "UUID", "-o", "value", state).strip() == STATE_UUID
    assert "/2/040700/0/0/.//" in run("debugfs", "-R", "ls -p /", state).splitlines()
    layout = metadata["layout"]
    assert layout["bytes"] == disk_bytes and layout["p1"]["offset"] == MIB and layout["p1"]["bytes"] == 128 * MIB
    assert layout["p2"]["offset"] == 129 * MIB and layout["p2"]["bytes"] == 256 * MIB
    assert len({layout["disk_guid"], layout["p1"]["partuuid"], layout["p2"]["partuuid"]}) == 3
    # Check that the backup GPT header is actually at the declared last sector.
    with disk.open("rb") as stream:
        stream.seek(-512, os.SEEK_END)
        header = stream.read(512)
        assert header[:8] == b"EFI PART" and struct.unpack_from("<Q", header, 24)[0] == disk_bytes // 512 - 1
    bundle = work / f"bundle-{target.name}"
    bundle.mkdir()
    for part in ("rollback.ext4", "candidate.ext4"):
        os.link(image, bundle / part)
    plan = json.loads(run(sys.executable, PLAN, "plan", bundle, disk, "--kernel-release", release))
    assert plan["layout"] == layout and plan["root_uuid"] == ROOT_UUID and plan["state_uuid"] == STATE_UUID
    assert plan["images"] == dict.fromkeys(("candidate", "rollback"), metadata["sha256"]["root.ext4"])
    return layout


def verify_publication_failure(work):
    staging = work / "failed-staging"
    staging.mkdir()
    target = work / "failed-publication"
    names = ("state.ext4", "usb.img", "assembly.json")
    for name in names:
        (staging / name).write_text("verified fixture\n")
    real_link = os.link

    def failed_link(source, destination):
        if destination.name == "usb.img":
            raise OSError("synthetic publication failure")
        return real_link(source, destination)

    publish = runpy.run_path(str(ASSEMBLE))["publish"]
    with patch.object(os, "link", side_effect=failed_link):
        try:
            publish(staging, target, names)
        except OSError as error:
            assert str(error) == "synthetic publication failure"
        else:
            raise AssertionError("publication unexpectedly succeeded")
    assert not target.exists() and set(path.name for path in staging.iterdir()) == set(names)


def exercise(work):
    image = root_fixture(work, "root", STATE_UUID + "\n", (KERNEL,))
    before = sha(image)
    target = work / "usb"
    run(sys.executable, ASSEMBLE, image, target, timeout=30)
    layout = verify(work, image, target, 512 * MIB, KERNEL)
    assert sha(image) == before

    dual = root_fixture(work, "dual", STATE_UUID + "\n", (KERNEL, ALTERNATE))
    other = work / "other-usb"
    rejected(work, dual, other, "choose one explicitly")
    rejected(work, dual, other, "requested kernel release", "--kernel-release", "../invalid")
    disk_bytes = 385 * MIB + 33 * 512
    run(sys.executable, ASSEMBLE, dual, other, "--kernel-release", ALTERNATE, "--image-bytes", str(disk_bytes),
        timeout=30)
    second = verify(work, dual, other, disk_bytes, ALTERNATE)
    for part in ("p1", "p2"):
        assert layout[part]["partuuid"] != second[part]["partuuid"]
    assert layout["disk_guid"] != second["disk_guid"]

    absent = work / "absent"
    rejected(work, image, target, "choose a new output directory")
    rejected(work, image, absent, "fit both partitions", "--image-bytes", str(disk_bytes - 512))
    rejected(work, image, absent, "512-byte sectors", "--image-bytes", str(disk_bytes + 1))
    symlink = work / "root-link.ext4"
    symlink.symlink_to(image)
    rejected(work, symlink, absent, "expected a regular file")
    output_link = work / "output-link"
    output_link.symlink_to(absent)
    rejected(work, image, output_link, "choose a new output directory")
    fifo = work / "pipe"
    os.mkfifo(fifo)
    rejected(work, fifo, absent, "expected a regular file")
    rejected(work, work, absent, "expected a regular file")
    duplicate = root_fixture(work, "duplicate", ROOT_UUID + "\n", (KERNEL,))
    rejected(work, duplicate, absent, "distinct from the root UUID")
    invalid = root_fixture(work, "bad-policy", "invalid\n", (KERNEL,))
    rejected(work, invalid, absent, "containing a UUID")
    padded = root_fixture(work, "padded", STATE_UUID + "\n", (KERNEL,), 64 * MIB)
    rejected(work, padded, absent, "exactly 128 MiB")
    with padded.open("r+b") as stream:
        stream.truncate(128 * MIB)
    rejected(work, padded, absent, "must fill the 128 MiB partition")
    assert sha(image) == before
    verify_publication_failure(work)
    print("PASS private regular images, fresh GPT, blank p2, readback hashes, planner compatibility and rejection cleanup")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="revival-usb-assembly-test-") as directory:
        exercise(Path(directory))
