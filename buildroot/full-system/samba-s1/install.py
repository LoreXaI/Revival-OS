#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a private S1 daemon for one verified, offline S0 staging root."""

import argparse
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CESA = runpy.run_path(str(HERE.parent / "install-samba-cesa.py"))
digest, elf, needed = (CESA[name] for name in ("digest", "elf", "needed"))
S0, GNUTLS = CESA["PRIVATE"], CESA["PRIVATE_LIB"]
S1 = "usr/libexec/revival/samba-s1/smbd"
BRIDGE = "usr/lib/revival/samba-s1/tx.so"
MANIFEST = "usr/share/revival/samba-s1/SHA256SUMS"
NETTLE = "usr/lib/libnettle.so.8.10"
PINNED = {
    CESA["STOCK"]: CESA["TRUST"][CESA["STOCK"]],
    S0: "c1782d08c9a0ff5915cc8f9949c0b96e775d324c6c03f0eb0354ff45001bf564",
    GNUTLS: "6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4",
    NETTLE: "1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8",
    "usr/lib/samba/libcli-smb-common-private-samba.so":
        "0b0b5db34845c59d5842d41d644572bedae8e763a594e7512b360d47bce50bd7",
    "usr/lib/samba/libsmbd-base-private-samba.so":
        "fd14504c3d48974f21ec6f07a1c6c0a121f76fed7fff70b58a15863112cee8e4",
}
# kit/clean-preview-link-metadata.py removes one unused .dynstr entry
# from the reviewed private library before packaging the release template.
TEMPLATE_GNUTLS = "98aad495e1b972ba04188d1fe8b0e1c596798f099c7e9a225f0a53accc47a328"
SCRIPTS = {
    "usr/sbin/revival-smb-read-only": HERE.parent / "revival-smb-read-only",
    "usr/sbin/revival-discovery": HERE.parent / "discovery/revival-discovery",
}
BASE_SCRIPTS = {
    "usr/sbin/revival-smb-read-only": "732dc30115b72675bdb883b5e422fe818cdca30e89d854ff658851cda0e9c0d7",
    "usr/sbin/revival-discovery": "43a74d505718a508809aaf5c83217df7646fcbd8721b3ddbf4fcdb151c991786",
}


def regular(root, name):
    path = root / name
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"expected regular staged file: {name}")
    return path


def verify(root, overlay, pins=PINNED):
    for name, expected in pins.items():
        if digest(regular(root, name)) != expected:
            raise ValueError(f"unreviewed S0 ABI: {name}")
    if str((root / "usr/lib/libnettle.so.8").readlink()) != Path(NETTLE).name:
        raise ValueError("unexpected Nettle SONAME link")
    for name, source in SCRIPTS.items():
        expected = BASE_SCRIPTS[name] if overlay else digest(source)
        if digest(regular(root, name)) != expected:
            raise ValueError(f"unexpected service script: {name}")
    manifest = regular(root, "usr/share/revival/samba-cesa/SHA256SUMS").read_text().splitlines()
    for name in (CESA["STOCK"], S0, GNUTLS):
        if manifest.count(f"{pins[name]}  {name}") != 1:
            raise ValueError(f"incomplete CESA manifest: {name}")


def build(root, stage, cc, patchelf, headers):
    bridge, binary = stage / "tx.so", stage / "smbd"
    lib = root / "usr/lib"
    cmd = [cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
           "-fstack-protector-strong", "-D_FORTIFY_SOURCE=2", "-fPIC",
           "-pthread", "-shared", "-Wl,-z,now,-z,relro,-z,defs",
           f"-Wl,--version-script={HERE / 'exports.map'}"]
    if headers:
        cmd.append(f"-I{headers}")
    subprocess.run([*cmd, HERE / "bridge.c", HERE / "tx.c",
                    f"-L{lib / 'revival/samba-cesa'}", f"-L{lib}",
                    f"-Wl,-rpath-link,{lib}:{root / 'lib'}",
                    "-l:libgnutls.so.30", "-l:libnettle.so.8", "-ldl", "-s",
                    "-o", bridge], check=True)
    shutil.copyfile(root / S0, binary)
    subprocess.run([patchelf, "--add-needed", f"/{BRIDGE}", binary], check=True)
    for path in (binary, bridge):
        CESA["check_arm"](path)
    if (needed(binary) != [f"/{BRIDGE}", *needed(root / S0)]
            or needed(binary)[1] != f"/{GNUTLS}"
            or re.findall(r"Library runpath: .*", elf(binary, "-d")) != ["Library runpath: [/usr/lib/samba]"]
            or "/lib/ld-linux.so.3" not in elf(binary, "-l")):
        raise ValueError("incorrect S1 loader order or interpreter")
    symbols = {name for name, kind, *_ in CESA["exports"](bridge) if kind != "OBJECT"}
    if (symbols != {"smb2_signing_encrypt_pdu@@SAMBA_4.22.11_PRIVATE_SAMBA",
                    "gnutls_aead_cipher_encryptv2@@GNUTLS_3_6_10"}
            or set(needed(bridge)) != {"libgnutls.so.30", "libnettle.so.8", "libc.so.6", "ld-linux.so.3"}
            or re.search(r"\((?:RUNPATH|RPATH|TEXTREL)\)", elf(bridge, "-d"))):
        raise ValueError("incorrect S1 exports or dependencies")
    return {S1: binary, BRIDGE: bridge}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="offline staging root with private S0 already installed")
    parser.add_argument("cc", help="ARMv5 soft-float compiler")
    parser.add_argument("patchelf", help="Buildroot host patchelf")
    parser.add_argument("--headers", type=Path, help="target GnuTLS and Nettle includes outside CC sysroot")
    parser.add_argument("--overlay", type=Path, help="new S1 and discovery overlay for unmodified candidate S0")
    parser.add_argument("--template", action="store_true", help="require the sanitized r5 library")
    parser.add_argument("--auto", action="store_true", help="retain S0 for other verified CESA builds")
    args = parser.parse_args()
    if args.overlay and (args.template or args.auto):
        parser.error("an overlay requires the exact private S0 input")
    root = args.root.resolve(strict=True)
    if root == Path("/") or not root.is_dir():
        parser.error("choose an offline staging root")
    os.umask(0o022)
    pins = PINNED | {GNUTLS: TEMPLATE_GNUTLS} if args.template else PINNED
    if args.auto and digest(regular(root, GNUTLS)) != pins[GNUTLS]:
        # Only a clean S0 tree may skip the S1 install. Never leave a stale
        # package selectable by the service on a different ABI.
        for name in (S1, BRIDGE, MANIFEST):
            if (root / name).exists() or (root / name).is_symlink():
                raise ValueError(f"unexpected S1 payload: {name}")
        print("Keeping S0: this CESA library is outside the r5 S1 profile", file=sys.stderr)
        return
    verify(root, args.overlay is not None, pins)
    destination = root
    with tempfile.TemporaryDirectory() as work:
        payload = build(root, Path(work), args.cc, args.patchelf, args.headers)
        # The S1 manifest covers the daemon and bridge ABI. The accompanying
        # service scripts and discovery probe belong to the overlay inventory.
        checksums = pins | {name: digest(path) for name, path in payload.items()}
        if args.overlay:
            discovery = runpy.run_path(str(HERE.parent / "discovery/install-discovery.py"))
            listener = discovery["LISTENER"]
            probe = Path(work) / listener
            discovery["build_listener"](args.cc, probe)
            CESA["check_arm"](probe)
            args.overlay.mkdir()
            destination = args.overlay.resolve(strict=True)
            payload.update(SCRIPTS)
            payload[str(listener)] = probe
        manifest = Path(work) / "SHA256SUMS"
        manifest.write_text("".join(f"{sha}  {name}\n" for name, sha in checksums.items()), encoding="ascii")
        payload[MANIFEST] = manifest
        for name in payload:
            path = destination / name
            if path.resolve() != path or path.exists() or path.is_symlink():
                raise ValueError(f"existing or indirect package path: {name}")
        for name, source in payload.items():
            path = destination / name
            path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            shutil.copyfile(source, path)
            path.chmod(0o644 if name == MANIFEST else 0o755)
            if digest(path) != digest(source):
                raise ValueError(f"copy mismatch: {name}")
            print(f"{digest(path)}  {name}")


if __name__ == "__main__":
    main()
