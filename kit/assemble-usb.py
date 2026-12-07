#!/usr/bin/env python3
"""Assemble a private, regular USB disk image from a Revival ext4 root."""

import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4


CHECK = runpy.run_path(str(Path(__file__).resolve().parents[1] / "buildroot/full-system/usb-release-update.py"))
SECTOR = CHECK["SECTOR"]
MIB = 1 << 20
ROOT_BYTES = 128 * MIB
STATE_BYTES = 256 * MIB
ROOT_OFFSET = MIB
STATE_OFFSET = ROOT_OFFSET + ROOT_BYTES
GPT_TAIL = 33 * SECTOR
DEFAULT_DISK_BYTES = 512 * MIB
KERNEL_RELEASE = re.compile(r"[0-9][0-9A-Za-z_.+-]*")
STATE_POLICY = "/etc/revival/state-uuid"


def filesystem_query(stream, command):
    result = subprocess.run(["debugfs", "-R", command, CHECK["fd_path"](stream)],
                            pass_fds=(stream.fileno(),), capture_output=True, check=True,
                            env={**os.environ, "LC_ALL": "C"})
    return result.stdout.decode("ascii", errors="replace")


def inode(stream, path, kind):
    return re.search(rf"\bType: {kind}\s+Mode:\s+([0-7]{{4}}).*?\n"
                     r"User:\s+(\d+)\s+Group:\s+(\d+)[^\n]*?\bSize:\s+(\d+)",
                     filesystem_query(stream, f"stat {path}"), re.S)


def module_index(root, release):
    index = inode(root, f"/lib/modules/{release}/modules.dep", "regular")
    return index is not None and int(index[4]) > 0


def kernel_release(root, requested):
    if requested is not None:
        if not KERNEL_RELEASE.fullmatch(requested) or not module_index(root, requested):
            raise ValueError("the requested kernel release does not have a nonempty modules.dep in the root")
        return requested
    releases = []
    for row in filesystem_query(root, "ls -p /lib/modules").splitlines():
        fields = row.split("/")
        if (len(fields) >= 6 and fields[2].startswith("04") and KERNEL_RELEASE.fullmatch(fields[5])
                and module_index(root, fields[5])):
            releases.append(fields[5])
    if len(releases) != 1:
        raise ValueError("expected one kernel module release, or choose one explicitly with --kernel-release")
    return releases[0]


def verify_root(root, requested_release):
    if CHECK["size"](root) != ROOT_BYTES:
        raise ValueError("the root image must be exactly 128 MiB for the RC25 updater")
    root_path = CHECK["fd_path"](root)
    root_uuid = CHECK["filesystem_uuid"](root, 0, ROOT_BYTES)
    CHECK["run"](["e2fsck", "-f", "-n", root_path], root)
    stats = filesystem_query(root, "stats")
    blocks = re.search(r"^Block count:\s+(\d+)$", stats, re.M)
    block_size = re.search(r"^Block size:\s+(\d+)$", stats, re.M)
    if not blocks or not block_size or int(blocks[1]) * int(block_size[1]) != ROOT_BYTES:
        raise ValueError("the root filesystem must fill the 128 MiB partition")
    policy = inode(root, STATE_POLICY, "regular")
    if not policy or policy.group(2, 3) != ("0", "0") or int(policy[1], 8) & 0o022 or policy[4] != "37":
        raise ValueError("expected a root-owned regular /etc/revival/state-uuid containing a UUID")
    state = filesystem_query(root, f"cat {STATE_POLICY}")
    state_uuid = CHECK["uuid"](state[:-1]) if state.endswith("\n") else ""
    if not state_uuid or state_uuid == root_uuid or state_uuid == "00000000-0000-0000-0000-000000000000":
        raise ValueError("the state UUID must be nonzero and distinct from the root UUID")
    if not inode(root, "/var/lib/revival-state", "directory"):
        raise ValueError("the root image is missing its state mountpoint")
    return root_uuid, state_uuid, kernel_release(root, requested_release)


def create_state(state, state_uuid):
    state.truncate(STATE_BYTES)
    path = CHECK["fd_path"](state)
    CHECK["run"](["mke2fs", "-q", "-F", "-t", "ext4", "-U", state_uuid,
                  "-E", "root_owner=0:0,lazy_itable_init=0,lazy_journal_init=0", path], state)
    CHECK["run"](["debugfs", "-w", "-R", "set_inode_field <2> mode 040700", path], state)
    if CHECK["blank_state"](state) != state_uuid:
        raise ValueError("the blank state filesystem does not match the root's UUID policy")
    os.fsync(state.fileno())


def create_gpt(disk, disk_bytes):
    disk.truncate(disk_bytes)
    expected = {"disk_guid": str(uuid4()), "bytes": disk_bytes}
    lines = ["label: gpt", "unit: sectors", f"label-id: {expected['disk_guid']}"]
    for part, offset, length in (("p1", ROOT_OFFSET, ROOT_BYTES), ("p2", STATE_OFFSET, STATE_BYTES)):
        partuuid = str(uuid4())
        expected[part] = {"partuuid": partuuid, "offset": offset, "bytes": length}
        lines.append(f"start={offset // SECTOR},size={length // SECTOR},type={CHECK['LINUX_FS']},uuid={partuuid}")
    subprocess.run(["sfdisk", "--quiet", "--no-reread", "--no-tell-kernel", "--wipe", "never",
                    "--wipe-partitions", "never", CHECK["fd_path"](disk)],
                   input="\n".join(lines) + "\n", text=True, capture_output=True, check=True,
                   pass_fds=(disk.fileno(),))
    return expected


def copy_partition(source, disk, offset, length):
    source.seek(0)
    disk.seek(offset)
    while length:
        block = source.read(min(length, MIB))
        if not block:
            raise ValueError("input filesystem image was truncated")
        if block.count(0) == len(block):
            disk.seek(len(block), os.SEEK_CUR)
        else:
            disk.write(block)
        length -= len(block)


def verify_disk(disk, expected, partitions):
    if CHECK["layout"](disk) != expected:
        raise ValueError("the GPT readback differs from the intended layout")
    for part, source, fs_uuid in partitions:
        offset, length = expected[part]["offset"], expected[part]["bytes"]
        digest = CHECK["digest"](source, 0, length)
        if CHECK["filesystem_uuid"](disk, offset, length) != fs_uuid or CHECK["digest"](disk, offset, length) != digest:
            raise ValueError(f"{part} readback differs from the source filesystem")
        yield digest


def publish(staging, output, names):
    output.mkdir(mode=0o700)
    published = []
    try:
        for name in names:
            target = output / name
            os.link(staging / name, target)
            published.append(target)
        directory = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except BaseException:
        for target in published:
            target.unlink(missing_ok=True)
        output.rmdir()
        raise


def assemble(root_path, output, requested_release, disk_bytes):
    if disk_bytes % SECTOR or disk_bytes < STATE_OFFSET + STATE_BYTES + GPT_TAIL:
        raise ValueError("the image size must use 512-byte sectors and fit both partitions and the backup GPT")
    if os.path.lexists(output):
        raise ValueError("choose a new output directory")
    with TemporaryDirectory(prefix=".revival-usb-", dir=output.parent) as temp:
        staging = Path(temp)
        with CHECK["regular"](root_path) as root:
            root_uuid, state_uuid, release = verify_root(root, requested_release)
            with (staging / "state.ext4").open("x+b") as state, (staging / "usb.img").open("x+b") as disk:
                create_state(state, state_uuid)
                layout = create_gpt(disk, disk_bytes)
                copy_partition(root, disk, ROOT_OFFSET, ROOT_BYTES)
                copy_partition(state, disk, STATE_OFFSET, STATE_BYTES)
                disk.flush()
                os.fsync(disk.fileno())
                root_sha, state_sha = verify_disk(disk, layout, (("p1", root, root_uuid), ("p2", state, state_uuid)))
                usb_sha = CHECK["digest"](disk, 0, disk_bytes)
        metadata = {"format": 1, "platform": CHECK["PLATFORM"], "kernel_release": release,
                    "root_uuid": root_uuid, "state_uuid": state_uuid, "layout": layout,
                    "sha256": {"root.ext4": root_sha, "state.ext4": state_sha, "usb.img": usb_sha}}
        with (staging / "assembly.json").open("x", encoding="utf-8") as record:
            json.dump(metadata, record, indent=2)
            record.write("\n")
            record.flush()
            os.fsync(record.fileno())
        publish(staging, output, ("state.ext4", "usb.img", "assembly.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root_ext4", type=Path, help="regular 128 MiB RC25 root image")
    parser.add_argument("new_output_directory", type=Path, help="new private directory for usb.img, state.ext4 and assembly.json")
    parser.add_argument("--kernel-release", help="select a kernel when the root contains multiple module releases")
    parser.add_argument("--image-bytes", type=int, default=DEFAULT_DISK_BYTES,
                        help="complete image length in bytes, a multiple of 512 (default: 512 MiB)")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        assemble(args.root_ext4, args.new_output_directory, args.kernel_release, args.image_bytes)
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"USB assembly failed: {error.cmd[0]} exited with status {error.returncode}\n")
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(1, f"USB assembly failed: {error}\n")
    print(f"USB image and private metadata: {args.new_output_directory}")


if __name__ == "__main__":
    main()
