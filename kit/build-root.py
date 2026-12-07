#!/usr/bin/env python3
"""Assemble a TS-419P+ Buildroot services root as a regular ext4 image."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import tempfile
import uuid


REPO = Path(__file__).resolve().parents[1]
SERVICES_BUILDER = REPO / "buildroot/phase5/build-services.sh"
ROOT_BUILDER = REPO / "buildroot/full-system/build-ext4-root.sh"
SERVICES_FILES = {"zImage", "kirkwood-ts419-6282.dtb", "rootfs.cpio.gz"}
KERNEL_FILES = {"zImage", "kirkwood.dtb", "linux.config", "modules.tar.gz", "revival-direct.uImage"}
CHECKSUM = re.compile(r"([0-9a-f]{64}) [ *]([a-zA-Z0-9._-]+)")


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def verified_artifacts(directory, names):
    checksums = {}
    for line in (directory / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        match = CHECKSUM.fullmatch(line)
        if not match or match[2] not in names or match[2] in checksums:
            raise ValueError(f"unexpected or duplicate entry in {directory / 'SHA256SUMS'}")
        checksums[match[2]] = match[1]
    if checksums.keys() != names:
        raise ValueError(f"expected SHA256SUMS for {', '.join(sorted(names))}")
    for name, expected in checksums.items():
        artifact = directory / name
        if not artifact.is_file() or digest(artifact) != expected:
            raise ValueError(f"input checksum mismatch: {artifact}")
    return checksums


def unpack_modules(archive, directory):
    with tarfile.open(archive, "r:gz") as modules:
        for member in modules.getmembers():
            path = PurePosixPath(member.name)
            if path.parts[:2] != ("lib", "modules") or ".." in path.parts:
                raise ValueError(f"unexpected member in modules archive: {member.name}")
        modules.extractall(directory, filter="data")
    releases = list((directory / "lib/modules").iterdir())
    if len(releases) != 1 or not releases[0].is_dir() or not (releases[0] / "modules.dep").is_file():
        raise ValueError("expected one module release with modules.dep")
    return releases[0]


def filesystem_uuid(value):
    try:
        parsed = uuid.UUID(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected a lowercase ext4 UUID") from error
    if not parsed.int or str(parsed) != value:
        raise argparse.ArgumentTypeError("expected a nonzero lowercase ext4 UUID")
    return value


def debugfs(image, command):
    return subprocess.check_output(["debugfs", "-R", command, image], text=True, stderr=subprocess.PIPE,
                                   env=dict(os.environ, LC_ALL="C"))


def verify_root(image, root_uuid, state_uuid, with_keys, modules):
    actual_uuid = subprocess.check_output(["blkid", "-p", "-s", "UUID", "-o", "value", image], text=True).strip()
    if actual_uuid != root_uuid or debugfs(image, "cat /etc/revival/state-uuid") != f"{state_uuid}\n":
        raise ValueError("assembled root has an unexpected filesystem or state UUID")
    for key in ("/etc/dropbear/host_key", "/root/.ssh/authorized_keys"):
        if debugfs(image, f"stat {key}").startswith("Inode:") != with_keys:
            raise ValueError(f"unexpected enrollment state for {key}")
    if modules is not None and not debugfs(image, f"stat /lib/modules/{modules.name}/modules.dep").startswith("Inode:"):
        raise ValueError("assembled root is missing the selected kernel modules")
    subprocess.run(["e2fsck", "-fn", image], check=True)


def assemble(args, root_uuid, state_uuid, temporary):
    services = args.services_images
    if services is None:
        build = temporary / "services"
        subprocess.run(["sh", SERVICES_BUILDER, build, "ts419"], check=True)
        services = build / "services_ts419-build/images"
    inputs = {"services": verified_artifacts(services, SERVICES_FILES)}

    modules = None
    if args.kernel_artifacts is not None:
        inputs["direct_kernel"] = verified_artifacts(args.kernel_artifacts, KERNEL_FILES)
        modules = unpack_modules(args.kernel_artifacts / "modules.tar.gz", temporary)

    # Keep the optional production overlay variables out of the services image.
    environment = {key: value for key, value in os.environ.items() if not key.startswith("REVIVAL_")}
    environment.update(REVIVAL_ROOT_UUID=root_uuid, REVIVAL_STATE_UUID=state_uuid, LC_ALL="C")
    image = temporary / "root.ext4"
    command = ["bash", ROOT_BUILDER, services / "rootfs.cpio.gz", args.host_key or "-",
               args.authorized_key or "-", image]
    if modules is not None:
        command.append(modules)
    subprocess.run(command, env=environment, check=True)
    verify_root(image, root_uuid, state_uuid, args.host_key is not None, modules)

    record = {
        "format": 1,
        "profile": "ts419-buildroot-services-base",
        "services_origin": "built" if args.services_images is None else "provided",
        "ssh_enrolled": args.host_key is not None,
        "root_uuid": root_uuid,
        "state_uuid": state_uuid,
        "direct_module_release": modules.name if modules is not None else None,
        "inputs_sha256": inputs,
        "root_sha256": digest(image),
    }
    manifest = temporary / "root-build.json"
    manifest.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    checksums = temporary / "SHA256SUMS"
    checksums.write_text(f"{record['root_sha256']}  root.ext4\n{digest(manifest)}  root-build.json\n", encoding="ascii")
    args.output.mkdir(mode=0o700)
    for file in (image, manifest, checksums):
        file.rename(args.output / file.name)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="The full RC25 assembly uses a production overlay and a separate USB layout in addition to this services base.",
    )
    parser.add_argument("output", type=Path, help="new output directory")
    parser.add_argument("--services-images", type=Path, help="trusted TS-419P+ services images with SHA256SUMS")
    parser.add_argument("--kernel-artifacts", type=Path, help="trusted direct kernel services artifacts with SHA256SUMS")
    parser.add_argument("--root-uuid", type=filesystem_uuid)
    parser.add_argument("--state-uuid", type=filesystem_uuid)
    parser.add_argument("--host-key", type=Path, help="Dropbear Ed25519 host key for one device")
    parser.add_argument("--authorized-key", type=Path, help="single administrator Ed25519 public key")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("run as an unprivileged user")
    if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
        parser.error("choose a new output directory with an existing parent")
    if bool(args.root_uuid) != bool(args.state_uuid) or (args.root_uuid is not None and args.root_uuid == args.state_uuid):
        parser.error("provide a pair of distinct UUIDs, or omit both to generate them")
    if bool(args.host_key) != bool(args.authorized_key):
        parser.error("provide both SSH keys, or omit both for an unprovisioned root")
    if args.host_key is not None and (not args.host_key.is_file() or not args.authorized_key.is_file()):
        parser.error("both SSH key inputs must be regular files")
    root_uuid = args.root_uuid or str(uuid.uuid4())
    state_uuid = args.state_uuid or str(uuid.uuid4())
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix=".revival-root-", dir=args.output.parent) as scratch:
            assemble(args, root_uuid, state_uuid, Path(scratch))
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Root assembly failed: {error}\n")
    print(f"Services root and build manifest: {args.output}")


if __name__ == "__main__":
    main()
