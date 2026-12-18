#!/usr/bin/env python3
"""Build a signed SWUpdate package for the native Revival app profile."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess
import tempfile


ABI = "armv5te-eabi5-softfloat-static"
PROFILE = "offline-fixture-v1"
AMULE_ABI = "armv5te-eabi5-softfloat-glibc"
AMULE_PROFILE = "amule-headless-v1"
MEDIA_PROFILE = "readymedia-v1"
MAX_BUNDLE = 64 * 1024 * 1024
MAX_PAYLOAD = 16 * 1024 * 1024
WORK_CLASSES = ("ordinary", "background")
WORKLOADS = {AMULE_PROFILE: (), MEDIA_PROFILE: ("scanner",)}


def description(version, manifest, executable, payload_name="app.elf"):
    manifest_sha = hashlib.sha256(manifest).hexdigest()
    executable_sha = hashlib.sha256(executable).hexdigest()
    return (
        f'software = {{\n version = "{version}";\n files: (\n'
        f'  {{ filename = "manifest.json"; type = "dummy"; sha256 = "{manifest_sha}"; }},\n'
        f'  {{ filename = "{payload_name}"; type = "dummy"; sha256 = "{executable_sha}"; }}\n );\n}};\n'
    ).encode()


def cpio_crc(entries):
    archive = bytearray()
    for inode, (name, data) in enumerate([*entries, ("TRAILER!!!", b"")], 1):
        filename = name.encode() + b"\0"
        mode = stat.S_IFREG | 0o400 if data else 0
        fields = (inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(filename), sum(data) & 0xFFFFFFFF)
        archive.extend(("070702" + "".join(f"{field:08x}" for field in fields)).encode())
        archive.extend(filename)
        archive.extend(b"\0" * (-len(archive) % 4))
        archive.extend(data)
        archive.extend(b"\0" * (-len(archive) % 4))
    archive.extend(b"\0" * (-len(archive) % 512))
    return archive


def build(package, metadata, executable, key):
    payload_name = "app.cpio.gz" if metadata["profile"] in (AMULE_PROFILE, MEDIA_PROFILE) else "app.elf"
    wire = (json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    signed = description(metadata["version"], wire, executable, payload_name)
    with tempfile.TemporaryDirectory(prefix="revival-app-signing-") as directory:
        descriptor = Path(directory) / "sw-description"
        descriptor.write_bytes(signed)
        signer = ["openssl", "dgst", "-sha256", "-sign", key, descriptor]
        signature = subprocess.check_output(signer, timeout=60)
    archive = cpio_crc((("sw-description", signed), ("sw-description.sig", signature),
                        ("manifest.json", wire), (payload_name, executable)))
    if len(archive) > MAX_BUNDLE:
        raise ValueError("Bundle larger than 64 MiB")
    with package.open("xb") as output:
        output.write(archive)


def armv5_file(path):
    attributes = subprocess.check_output(["readelf", "-A", path.resolve()], text=True, timeout=30)
    declared = re.findall(r"^\s*Tag_CPU_arch: (\S+)\s*$", attributes, re.MULTILINE)
    return declared in (["v5TE"], ["v5TEJ"])


def application_tree(tree, profile):
    if not tree.is_dir() or tree.is_symlink():
        raise ValueError("Expected an application staging tree")
    media = profile == MEDIA_PROFILE
    names = {"minidlnad"} if media else {"amuled", "amuleapi", "amulecmd", "ed2k"}
    entries = []
    for path in sorted(tree.rglob("*"), key=lambda item: item.relative_to(tree).as_posix()):
        if path.is_dir() and not path.is_symlink():
            continue
        local = path.relative_to(tree)
        name = local.as_posix()
        parts = local.parts
        if (len(parts) < 2 or len(parts) > 8 or len(name.encode()) >= 240 or
                any(not re.fullmatch(r"[A-Za-z0-9_+-][A-Za-z0-9_.+-]*", part) for part in parts) or
                path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= MAX_PAYLOAD):
            raise ValueError(f"Invalid staged path: {name}")
        folder = parts[0]
        if folder in ("bin", "lib"):
            candidate = parts[-1]
            approved = candidate in names if folder == "bin" else re.fullmatch(r"lib.+\.so(?:\..+)?", candidate)
            if len(parts) != 2 or not approved or not armv5_file(path):
                raise ValueError(f"Invalid ARMv5 artifact: {name}")
        elif folder != "licenses" and (media or folder != "share"):
            raise ValueError(f"Unsupported staged artifact: {name}")
        entries.append((name, path.read_bytes()))
    files = {name for name, _ in entries}
    if media:
        if "bin/minidlnad" not in files or not any(name.startswith("licenses/") for name in files):
            raise ValueError("Incomplete ReadyMedia executable or license files")
    else:
        required = {"bin/amuled", "bin/amuleapi", "bin/amulecmd", "share/amuleapi-static/index.html",
                    "share/amuleapi-static/js/api.js", "share/amuleapi-static/css/revival.css"}
        if not required.issubset(files):
            raise ValueError("Incomplete aMule executables or Revival web assets")
    archive = cpio_crc(entries)
    if len(archive) > 48 * 1024 * 1024 or len(entries) > 1024:
        raise ValueError("Unpacked application exceeds the RAM profile")
    packed = gzip.compress(archive, compresslevel=6, mtime=0)
    if len(packed) > MAX_PAYLOAD:
        raise ValueError("Compressed application exceeds the signed package profile")
    return packed


def amule_payload(tree):
    return application_tree(tree, AMULE_PROFILE)


def work_hints(profile, default, workloads):
    if default is None and not workloads:
        return {}
    if profile not in WORKLOADS:
        raise ValueError("Work classes require a managed service")
    if default is None:
        default = "ordinary"
    if default not in WORK_CLASSES:
        raise ValueError("Unsupported service class")
    hints = {}
    for spec in workloads:
        name, _, value = spec.partition("=")
        if name not in WORKLOADS[profile] or value not in WORK_CLASSES or name in hints:
            raise ValueError("Unsupported or duplicate workload declaration")
        if default == "background" and value != default:
            raise ValueError("A workload cannot raise its service priority")
        hints[name] = value
    return {"schema": 2, "work": {"default": default, "workloads": hints}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--work-class", choices=WORK_CLASSES, help="opt into a schema 2 default")
    parser.add_argument("--workload", action="append", default=[], metavar="NAME=CLASS")
    payload = parser.add_mutually_exclusive_group(required=True)
    payload.add_argument("--elf", type=Path)
    payload.add_argument("--tree", type=Path)
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", args.id):
        parser.error("ID must be a lowercase safe package name")
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", args.version) or any(
        int(part) > 65535 for part in args.version.split(".")
    ):
        parser.error("Version must contain three decimal components between 0 and 65535")
    if not 0 < len(args.name.encode()) <= 64 or any(ord(char) < 32 or ord(char) == 127 for char in args.name):
        parser.error("Name must contain 1 to 64 UTF-8 bytes")
    if args.tree:
        profiles = {"amule": AMULE_PROFILE, "media": MEDIA_PROFILE}
        if args.id not in profiles:
            parser.error("The application tree requires the aMule or ReadyMedia profile")
        profile = profiles[args.id]
        try:
            data = application_tree(args.tree, profile)
        except ValueError as error:
            parser.error(str(error))
        abi, api = AMULE_ABI, "revival-app-api-v2"
    else:
        if args.id in ("amule", "media") or not args.elf.is_file() or not 0 < args.elf.stat().st_size <= MAX_PAYLOAD:
            parser.error("The fixture requires a regular ELF no larger than 16 MiB and a separate app ID")
        if not armv5_file(args.elf):
            parser.error("Executable must declare ARMv5TE or ARMv5TEJ")
        data, abi, profile, api = args.elf.read_bytes(), ABI, PROFILE, "revival-app-api-v1"
    try:
        hints = work_hints(profile, args.work_class, args.workload)
    except ValueError as error:
        parser.error(str(error))
    build(args.output, {"schema": 1, "id": args.id, "name": args.name, "version": args.version, "abi": abi,
                       "profile": profile, "requires": [api], **hints}, data, args.key)


if __name__ == "__main__":
    main()
