#!/usr/bin/env python3
"""Assemble a private, fixed-layout first-boot archive and a redacted inventory."""

import argparse
import gzip
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
APPLETS = ("sh", "mount", "sleep", "cat", "ls", "grep", "dmesg", "uname", "head", "sha256sum")
DIRECTORIES = {
    "bin": 0o755, "sbin": 0o755, "proc": 0o755, "sys": 0o755, "dev": 0o755,
    "etc": 0o755, "etc/dropbear": 0o700, "etc/revival": 0o755,
    "root": 0o700, "root/.ssh": 0o700, "run": 0o755, "tmp": 0o700,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("gen-init-cpio", "busybox", "dropbear", "host-key", "authorized-key", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--link-local", choices=("eth0", "eth1"))
    args = parser.parse_args()
    os.umask(0o077)
    args.output.mkdir(mode=0o700)
    authorised = args.authorized_key.read_bytes().splitlines()
    if len(authorised) != 1 or not re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?", authorised[0]):
        raise ValueError("expected exactly one Ed25519 public key")
    subprocess.run(["ssh-keygen", "-lf", args.authorized_key], check=True, stdout=subprocess.DEVNULL)
    private = args.host_key.read_bytes()
    if len(private) != 83 or private[:15] != b"\0\0\0\x0bssh-ed25519":
        raise ValueError("expected an Ed25519 host key in Dropbear format")
    files = (
        ("bin/busybox", args.busybox, 0o755),
        ("sbin/dropbear", args.dropbear, 0o755),
        ("init", HERE / "init", 0o755),
        ("sbin/firstboot-network", HERE / "network-start", 0o755),
        ("etc/revival/network-event", HERE / "network-event", 0o755),
        ("etc/revival/network-common", HERE / "network-common", 0o644),
    )
    with tempfile.TemporaryDirectory(prefix="revival-firstboot-pack-") as name:
        work = Path(name)
        lines = [f"dir /{path} {mode:04o} 0 0" for path, mode in DIRECTORIES.items()]
        lines += ["nod /dev/console 0600 0 0 c 5 1", "nod /dev/null 0666 0 0 c 1 3"]
        lines += [f"slink /bin/{applet} busybox 0777 0 0" for applet in APPLETS]
        inventory = ["kind\tmode\tbytes\tsha256\tpath"]
        for path, mode in DIRECTORIES.items():
            inventory.append(f"dir\t{mode:04o}\t-\t-\t/{path}")
        inventory += ["char 5:1\t0600\t-\t-\t/dev/console", "char 1:3\t0666\t-\t-\t/dev/null"]
        inventory += [f"link\t0777\t-\tbusybox\t/bin/{applet}" for applet in APPLETS]

        def attach(path, data, mode, *, credential=False):
            file = f"payload-{len(lines)}"
            (work / file).write_bytes(data)
            lines.append(f"file /{path} {file} {mode:04o} 0 0")
            digest = "credential" if credential else hashlib.sha256(data).hexdigest()
            inventory.append(f"file\t{mode:04o}\t{len(data)}\t{digest}\t/{path}")

        for path, file, mode in files:
            data = file.read_bytes()
            if path in {"bin/busybox", "sbin/dropbear"} and not data.startswith(b"\x7fELF"):
                raise ValueError(f"{path} is not ELF")
            attach(path, data, mode)
        attach("etc/passwd", b"root:x:0:0:Revival first boot:/root:/bin/sh\n", 0o644)
        attach("etc/group", b"root:x:0:\n", 0o644)
        attach("etc/shadow", b"root:*:1:0:99999:7:::\n", 0o600)
        attach("etc/shells", b"/bin/sh\n", 0o644)
        attach("etc/dropbear/host_key", private, 0o600, credential=True)
        attach("root/.ssh/authorized_keys", authorised[0] + b"\n", 0o600, credential=True)
        if args.link_local:
            attach("etc/revival/link-local", args.link_local.encode() + b"\n", 0o600)
        spec = work / "spec"
        spec.write_text("\n".join(lines) + "\n")
        archive = subprocess.check_output([args.gen_init_cpio.resolve(), "-t", "0", spec], cwd=work)
    (args.output / "initramfs.cpio").write_bytes(archive)
    (args.output / "initramfs.cpio.gz").write_bytes(gzip.compress(archive, mtime=0))
    (args.output / "initramfs.tsv").write_text("\n".join(inventory) + "\n")


if __name__ == "__main__":
    main()
