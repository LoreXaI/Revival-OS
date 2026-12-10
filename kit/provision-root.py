#!/usr/bin/env python3
"""Enroll one device in a verified Revival firmware template image offline."""

import argparse
from hashlib import file_digest
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory
import uuid


HERE = Path(__file__).resolve().parent
ROOT = runpy.run_path(str(HERE / "build-root.py"))
TEMPLATE = "/etc/revival/firmware-template"
LCD_MARKER = "/etc/revival/lcd-hardware"
FILES = (
    ("/etc/revival/state-uuid", "state-uuid", "644"),
    ("/etc/revival/usb-release-signers.pem", "release.pub", "644"),
    ("/etc/revival/app-signers.pem", "swupdate.pub", "644"),
    ("/etc/dropbear/host_key", "host-key", "600"),
    ("/root/.ssh/authorized_keys", "authorized-key", "600"),
)


def public_keys(args, work):
    private = args.host_key.read_bytes()
    if len(private) != 83 or not private.startswith(b"\0\0\0\x0bssh-ed25519"):
        raise ValueError("expected a Dropbear Ed25519 host key")
    (work / "host-key").write_bytes(private)
    lines = args.authorized_key.read_bytes().splitlines()
    if len(lines) != 1 or not re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?", lines[0]):
        raise ValueError("expected a single Ed25519 administrator public key")
    (work / "authorized-key").write_bytes(lines[0] + b"\n")
    subprocess.run(["ssh-keygen", "-lf", work / "authorized-key"], check=True, stdout=subprocess.DEVNULL)

    for source, name, kind in ((args.release_key, "release.pub", "ED25519"),
                               (args.swupdate_key, "swupdate.pub", "rsaEncryption")):
        key = work / name
        subprocess.run(["openssl", "pkey", "-pubin", "-in", source, "-pubout", "-out", key], check=True)
        details = subprocess.check_output(["openssl", "asn1parse", "-in", key], text=True)
        if not re.search(rf"OBJECT\s*:{kind}$", details, re.M):
            raise ValueError(f"{name} must be a public {kind} key")
        if kind == "rsaEncryption":
            size = subprocess.check_output(["openssl", "rsa", "-pubin", "-in", key, "-text", "-noout"], text=True)
            match = re.match(r"Public-Key: \(([0-9]+) bit\)", size)
            if not match or int(match[1]) < 2048:
                raise ValueError("the SWUpdate RSA key must use at least 2048 bits")


def provision(args):
    if args.template.is_symlink() or not args.template.is_file() or args.template.stat().st_size != 128 << 20:
        raise ValueError("expected a 128 MiB regular firmware template image")
    if not re.fullmatch(r"[a-f0-9]{64}", args.sha256):
        raise ValueError("expected the SHA-256 from the release manifest")
    root_uuid = args.root_uuid or str(uuid.uuid4())
    state_uuid = args.state_uuid or str(uuid.uuid4())
    if root_uuid == state_uuid or bool(args.root_uuid) != bool(args.state_uuid):
        raise ValueError("provide both UUIDs and keep them distinct, or omit both")
    if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
        raise ValueError("choose a new output file with an existing parent")
    with TemporaryDirectory(prefix=".revival-enroll-", dir=args.output.parent) as temp:
        work = Path(temp)
        image = work / "root.ext4"
        shutil.copyfile(args.template, image)
        with image.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != args.sha256:
                raise ValueError("firmware template SHA-256 differs from the release manifest")
        debug = ROOT["debugfs"]
        forbidden = [target for target, _, _ in FILES] + [LCD_MARKER]
        if debug(image, f"cat {TEMPLATE}") != "1\n" or any(
                debug(image, f"stat {target}").startswith("Inode:") for target in forbidden):
            raise ValueError("the image is not an unprovisioned firmware template")
        public_keys(args, work)
        (work / "state-uuid").write_text(state_uuid + "\n", encoding="ascii")
        files = list(FILES)
        if args.lcd_a125:
            if not debug(image, "stat /usr/libexec/revival/chassis/qcontrol-lcd").startswith("Inode:"):
                raise ValueError("the template does not include the A125 controller")
            (work / "lcd-hardware").write_text("qu43-v1.3-a125-uart0\n", encoding="ascii")
            files.append((LCD_MARKER, "lcd-hardware", "644"))
        operations = []
        for target, name, mode in files:
            operations.extend((f"write {name} {target}", f"set_inode_field {target} mode 0100{mode}"))
        operations.append(f"rm {TEMPLATE}")
        (work / "enroll").write_text("\n".join(operations) + "\n", encoding="ascii")
        subprocess.run(["debugfs", "-w", "-f", "enroll", "root.ext4"], cwd=work, check=True,
                       capture_output=True)
        for target, name, mode in files:
            subprocess.run(["debugfs", "-R", f"dump {target} readback", "root.ext4"], cwd=work, check=True,
                           capture_output=True)
            metadata = debug(image, f"stat {target}")
            if ((work / "readback").read_bytes() != (work / name).read_bytes()
                    or not re.search(rf"Mode:\s+0{mode}\b", metadata)
                    or not re.search(r"User:\s+0\s+Group:\s+0\b", metadata)):
                raise ValueError(f"enrollment readback differs at {target}")
            (work / "readback").unlink()
        if debug(image, f"stat {TEMPLATE}").startswith("Inode:"):
            raise ValueError("the firmware template marker was not removed")
        subprocess.run(["tune2fs", "-U", root_uuid, image], check=True, capture_output=True)
        ROOT["verify_root"](image, root_uuid, state_uuid, True, None)
        os.link(image, args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("template", "host-key", "authorized-key", "release-key", "swupdate-key", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--sha256", required=True, help="published digest of the 128 MiB template")
    parser.add_argument("--root-uuid", type=ROOT["filesystem_uuid"])
    parser.add_argument("--state-uuid", type=ROOT["filesystem_uuid"])
    parser.add_argument("--lcd-a125", action="store_true", help="enable the panel on a verified QU43 v1.3 A125 unit")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        provision(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Provisioning failed: {error}\n")
    print("Device enrollment verified. Keep the provisioned root with the device's private records.")


if __name__ == "__main__":
    main()
