#!/usr/bin/env python3
"""Verify a signed Revival p1 update and an optional readback of a regular GPT image."""

import argparse
from contextlib import contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess


PLATFORM = "qnap-ts419p-plus-armv5"
SECTOR = 512
LINUX_FS = "0fc63daf-8483-4772-8e79-3d69d8477de4"
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
ROOT_FILES = {"candidate": "candidate.ext4", "rollback": "rollback.ext4"}


@contextmanager
def regular(path):
    handle = os.open(path, os.O_PATH | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            raise ValueError(f"expected a regular file: {path}")
        fd = os.open(f"/proc/self/fd/{handle}", os.O_RDONLY)
    finally:
        os.close(handle)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(fd)
        yield stream
        ended = os.fstat(fd)
        if (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns) != (
            ended.st_size, ended.st_mtime_ns, ended.st_ctime_ns
        ):
            raise ValueError(f"file changed during verification: {path}")


def fd_path(stream):
    return f"/proc/self/fd/{stream.fileno()}"


def run(argv, *streams):
    return subprocess.run(argv, pass_fds=tuple(stream.fileno() for stream in streams),
                          capture_output=True, check=True).stdout


def size(stream):
    return os.fstat(stream.fileno()).st_size


def digest(stream, offset, length):
    result = hashlib.sha256()
    while length:
        block = os.pread(stream.fileno(), min(length, 1 << 20), offset)
        if not block:
            raise ValueError("unexpected end of image")
        result.update(block)
        offset += len(block)
        length -= len(block)
    return result.hexdigest()


def uuid(value):
    if not UUID.fullmatch(value):
        raise ValueError("invalid filesystem or GPT UUID")
    return value


def layout(stream, count=2):
    path = fd_path(stream)
    run(["sfdisk", "--verify", path], stream)
    table = json.loads(run(["sfdisk", "--json", path], stream))["partitiontable"]
    if table.get("label") != "gpt" or table.get("sectorsize") != SECTOR or len(table["partitions"]) != count:
        raise ValueError(f"expected a GPT disk image with {count} 512-byte-sector partition(s)")
    disk = {"disk_guid": uuid(table["id"].lower()), "bytes": size(stream)}
    for number, entry in enumerate(table["partitions"], start=1):
        offset, length = entry["start"] * SECTOR, entry["size"] * SECTOR
        if (entry["type"].lower() != LINUX_FS or entry["node"] != f"{path}p{number}"
                or offset < table["firstlba"] * SECTOR or length <= 0 or offset + length > size(stream)):
            raise ValueError("unexpected GPT entry")
        disk[f"p{number}"] = {"partuuid": uuid(entry["uuid"].lower()), "offset": offset, "bytes": length}
    if count == 2:
        first, second = disk["p1"], disk["p2"]
        if first["partuuid"] == second["partuuid"] or first["offset"] + first["bytes"] > second["offset"]:
            raise ValueError("GPT entry identifiers or extents collide")
    return disk


def filesystem_uuid(stream, offset, length):
    output = run(["blkid", "-p", "-s", "UUID", "-s", "TYPE", "-o", "export",
                  "-O", str(offset), "-S", str(length), fd_path(stream)], stream).decode()
    fields = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
    if fields.get("TYPE") != "ext4":
        raise ValueError("expected ext4")
    return uuid(fields.get("UUID", ""))


def blank_state(state):
    if size(state) != 256 << 20:
        raise ValueError("the initial state image must occupy 256 MiB")
    path = fd_path(state)
    run(["e2fsck", "-f", "-n", path], state)
    root = run(["debugfs", "-R", "ls -p /", path], state).decode().splitlines()
    recovery = run(["debugfs", "-R", "ls -p /lost+found", path], state).decode().splitlines()
    fields = [line.split("/") for line in root if line and not line.startswith("/0/")]
    if ({field[5] for field in fields} != {".", "..", "lost+found"}
            or not all(field[2:5] == ["040700", "0", "0"] for field in fields)
            or {line.split("/")[5] for line in recovery if line and not line.startswith("/0/")} != {".", ".."}):
        raise ValueError("the initial state image must be empty with a root-owned 0700 root")
    return filesystem_uuid(state, 0, size(state))


def catalog(before, roots, images, kernel_release, initial_state=None, after=None, rollback=False):
    installing_state = initial_state is not None and not rollback
    disk = layout(after if installing_state else before)
    p1, p2 = disk["p1"], disk["p2"]
    root_uuid = filesystem_uuid(roots["rollback"], 0, size(roots["rollback"]))
    if initial_state is not None:
        state_uuid = blank_state(initial_state)
        if p2["offset"] != p1["offset"] + p1["bytes"] or p2["bytes"] != size(initial_state):
            raise ValueError("the initial p2 must be directly after p1 and match the initial state image size")
        if installing_state and layout(before, 1) != {key: value for key, value in disk.items() if key != "p2"}:
            raise ValueError("initial state provisioning changed an existing disk or p1 identity")
        if rollback and filesystem_uuid(before, p2["offset"], p2["bytes"]) != state_uuid:
            raise ValueError("existing p2 no longer matches the signed state UUID")
    else:
        state_uuid = filesystem_uuid(before, p2["offset"], p2["bytes"])
    if root_uuid == state_uuid:
        raise ValueError("root and state must have distinct UUIDs")

    for role, stream in roots.items():
        if size(stream) != p1["bytes"] or filesystem_uuid(stream, 0, size(stream)) != root_uuid:
            raise ValueError(f"{role} does not match the existing p1 size and UUID")
        path = fd_path(stream)
        run(["e2fsck", "-f", "-n", path], stream)
        state = run(["debugfs", "-R", "cat /etc/revival/state-uuid", path], stream)
        modules = run(["debugfs", "-R", f"cat /lib/modules/{kernel_release}/modules.dep", path], stream)
        accepted_state = {(state_uuid + "\n").encode()}
        if role == "rollback" and initial_state is not None:
            accepted_state.add(b"")  # Old p1 existed before the dedicated state volume.
        if state not in accepted_state or not modules.strip():
            raise ValueError(f"{role} did not retain the p2 binding or expected kernel module index")
    return {"format": 1, "platform": PLATFORM, "kernel_release": kernel_release,
            "root_uuid": root_uuid, "state_uuid": state_uuid, "layout": disk, "images": images}


def authenticate(bundle, key, stack):
    if bundle.resolve() in key.resolve().parents:
        raise ValueError("the trusted public key must be outside the bundle")
    document, signature, trusted_key = [stack.enter_context(regular(path))
                                        for path in (bundle / "release.json", bundle / "release.sig", key)]
    der = run(["openssl", "pkey", "-pubin", "-in", fd_path(trusted_key), "-pubout", "-outform", "DER"], trusted_key)
    ed25519 = bytes.fromhex("302a300506032b6570032100")  # Ed25519 SubjectPublicKeyInfo prefix.
    if len(der) != 44 or not der.startswith(ed25519) or size(signature) != 64 or not 0 < size(document) <= 16384:
        raise ValueError("expected an Ed25519 public key, detached signature and small release manifest")
    run(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", fd_path(trusted_key),
         "-in", fd_path(document), "-sigfile", fd_path(signature)], trusted_key, document, signature)
    return json.load(document)


def check_readback(before, after, expected, direction):
    if size(after) != size(before) or layout(after) != expected["layout"]:
        raise ValueError("readback GPT or disk length changed")
    p1 = expected["layout"]["p1"]
    start, length = p1["offset"], p1["bytes"]
    end = start + length
    if digest(after, start, length) != expected["images"][direction]:
        raise ValueError("readback p1 does not match the signed image")
    for offset, count in ((0, start), (end, size(before) - end)):
        if digest(before, offset, count) != digest(after, offset, count):
            raise ValueError("readback changed bytes outside p1, including possible p2 state")


def check_initial_readback(before, after, expected):
    for header, entries in ((SECTOR, 2), (size(before) - SECTOR, size(before) // SECTOR - 33)):
        old, new = [os.pread(stream.fileno(), SECTOR, header) for stream in (before, after)]
        for data in (old, new):
            if data[:8] != b"EFI PART" or struct.unpack_from("<QII", data, 72) != (entries, 128, 128):
                raise ValueError("initial provisioning expects standard primary/backup GPT table windows")
        # GPT headers may change only their own CRC and the partition-array CRC.
        if old[:16] + old[20:88] + old[92:] != new[:16] + new[20:88] + new[92:]:
            raise ValueError("initial provisioning changed unrelated GPT header fields")
        table = entries * SECTOR
        for offset, length in ((table, 128), (table + 256, 126 * 128)):
            if digest(before, offset, length) != digest(after, offset, length):
                raise ValueError("initial provisioning changed a GPT entry other than p2")
        if os.pread(after.fileno(), 8, table + 128 + 48) != bytes(8):
            raise ValueError("initial p2 must use standard writable partition attributes")
    disk = expected["layout"]
    p1, p2 = disk["p1"], disk["p2"]
    for role, part in (("candidate", p1), ("empty_state", p2)):
        if digest(after, part["offset"], part["bytes"]) != expected["images"][role]:
            raise ValueError(f"initial readback {role} bytes differ from the release bundle")
    p1_offset = p1["offset"]
    p2_end = p2["offset"] + p2["bytes"]
    backup_entries = size(before) - 33 * SECTOR
    unchanged = ((0, SECTOR), (34 * SECTOR, p1_offset - 34 * SECTOR),
                 (p2_end, backup_entries - p2_end))
    if any(count < 0 or digest(before, offset, count) != digest(after, offset, count)
           for offset, count in unchanged):
        raise ValueError("initial readback changed bytes outside p1, p2 and the GPT tables")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "verify"))
    parser.add_argument("bundle", type=Path, help="directory containing candidate.ext4 and rollback.ext4")
    parser.add_argument("before", type=Path, help="regular offline image of the complete USB disk")
    parser.add_argument("--kernel-release", required=True, help="independently established release on the NAS")
    parser.add_argument("--trusted-key", type=Path)
    parser.add_argument("--after", type=Path, help="optional regular offline readback image")
    parser.add_argument("--rollback", action="store_true", help="verify the rollback direction")
    parser.add_argument("--initial-state", action="store_true", help="use the separately provisioned blank state.ext4")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9][0-9A-Za-z_.+-]*", args.kernel_release):
        parser.error("invalid kernel release")
    if (args.mode == "verify" and not args.trusted_key) or (
        args.mode == "plan" and (args.trusted_key or args.rollback or (args.after and not args.initial_state))
    ):
        parser.error("verification requires --trusted-key; planning accepts --after only for initial state provisioning")
    if args.initial_state and not args.rollback and not args.after:
        parser.error("initial state provisioning requires a planned --after image")

    try:
        with ExitStack() as stack:
            signed = authenticate(args.bundle, args.trusted_key, stack) if args.trusted_key else None
            before = stack.enter_context(regular(args.before))
            after = stack.enter_context(regular(args.after)) if args.after else None
            roots = {role: stack.enter_context(regular(args.bundle / name)) for role, name in ROOT_FILES.items()}
            state = stack.enter_context(regular(args.bundle / "state.ext4")) if args.initial_state else None
            images = {role: digest(stream, 0, size(stream)) for role, stream in roots.items()}
            if state:
                images["empty_state"] = digest(state, 0, size(state))
            if args.mode == "verify" and (not isinstance(signed, dict) or signed.get("images") != images):
                raise ValueError("payload hashes do not match the signed manifest")
            expected = catalog(before, roots, images, args.kernel_release, initial_state=state,
                               after=after, rollback=args.rollback)
            if args.mode == "verify" and signed != expected:
                raise ValueError("image identities or GPT layout do not match the signed manifest")
            source, destination = ("candidate", "rollback") if args.rollback else ("rollback", "candidate")
            p1 = expected["layout"]["p1"]
            before_p1 = digest(before, p1["offset"], p1["bytes"])
            if not args.rollback and before_p1 != expected["images"][source]:
                raise ValueError(f"existing p1 does not match the authorized {source} image")
            if after and args.initial_state and not args.rollback:
                check_initial_readback(before, after, expected)
            elif after:
                check_readback(before, after, expected, destination)
        if args.mode == "plan":
            print(json.dumps(expected, sort_keys=True, indent=2))
        else:
            print("PASS signature, p1 UUID and both root images, p2 UUID and GPT")
            if args.rollback and before_p1 != expected["images"][source]:
                print("Rollback explicitly selected from an interrupted, altered or already restored p1")
            if args.after and args.initial_state and not args.rollback:
                print("PASS initial p1, blank p2 and unchanged data outside the two partitions and GPT")
            elif args.after:
                print("PASS readback p1 and every byte outside p1, including p2")
    except (OSError, ValueError, KeyError, IndexError, struct.error, subprocess.CalledProcessError) as error:
        parser.exit(1, f"USB release verification failed: {error}\n")


if __name__ == "__main__":
    main()
