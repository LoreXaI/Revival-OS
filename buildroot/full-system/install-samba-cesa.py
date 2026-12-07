#!/usr/bin/env python3
"""Install the exact reviewed Samba-only GnuTLS and HW1 transport into a staging root."""

import argparse
from hashlib import file_digest
import os
from pathlib import Path
import re
import shutil
import subprocess


RELEASE = "6.12.119-hw1-revival-direct-services"
VERMAGIC = f"{RELEASE} ARMv5 p2v8"
STOCK = "usr/sbin/smbd"
STOCK_LIB = "usr/lib/libgnutls.so.30.42.0"
PRIVATE = "usr/libexec/revival/samba-cesa/smbd"
PRIVATE_LIB = "usr/lib/revival/samba-cesa/libgnutls.so.30"
MODULE = f"lib/modules/{RELEASE}/extra/revival/algif_skcipher.ko"
TRUST = {
    STOCK: "ae67674c9ad714cfd8704a3001b0d34bca473640d8baebaee038d3edf570f37a",
    STOCK_LIB: "83c6166584db7907eebea947e21a49133e4d258ab607a4634384212b653fb0b2",
    MODULE: "0e2c7da0e72b7047b61d498097147274f7c316b2d1120ba0a491ce6a3b01f643",
}
TRUSTED_PRIVATE_LIBRARIES = {
    "c827b24f9a32277e5e0eceb954debc4d88dd90e9db7375dafb04c05d63249f42",
    "6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4",
}


def run(*args):
    return subprocess.check_output(args, text=True)


def elf(path, *flags):
    return run("readelf", "-W", *flags, path)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def needed(path):
    return re.findall(r"\(NEEDED\).*\[([^]]+)\]", elf(path, "-d"))


def exports(path):
    result = set()
    for row in elf(path, "--dyn-syms").splitlines():
        fields = row.split()
        if len(fields) >= 8 and fields[0].endswith(":"):
            _, _, size, kind, binding, visibility, index, name, *_ = fields
            if index != "UND" and binding in {"GLOBAL", "WEAK"}:
                result.add((name, kind, binding, visibility, size if kind == "OBJECT" else ""))
    return result


def check_arm(path, *, module=False):
    header = elf(path, "-h", "-A")
    if (not re.search(r"Machine:\s+ARM", header) or "ELF32" not in header
            or "Version5 EABI" not in header or "Tag_CPU_arch: v5TE" not in header
            or (not module and "soft-float ABI" not in header) or "hard-float ABI" in header):
        raise ValueError(f"unexpected ARMv5 EABI: {path}")


def install(root, gnutls, transport, patchelf):
    if gnutls.is_symlink() or not gnutls.is_file():
        raise ValueError("expected a regular file for the reviewed private GnuTLS input")
    library_digest = digest(gnutls)
    if library_digest not in TRUSTED_PRIVATE_LIBRARIES:
        raise ValueError("the private GnuTLS input does not match a reviewed SHA-256")
    trust = TRUST | {PRIVATE_LIB: library_digest}
    before = {STOCK: root / STOCK, STOCK_LIB: root / STOCK_LIB, PRIVATE_LIB: gnutls, MODULE: transport}
    for path, filename in before.items():
        if filename.is_symlink() or not filename.is_file() or digest(filename) != trust[path]:
            raise ValueError(f"the reviewed input does not match SHA-256: {path}")
        check_arm(filename, module=path == MODULE)
    runtime_link = root / "usr/lib/libgnutls.so.30"
    if not runtime_link.is_symlink() or str(runtime_link.readlink()) != Path(STOCK_LIB).name:
        raise ValueError("unexpected stock GnuTLS SONAME link")
    if ("Library soname: [libgnutls.so.30]" not in elf(gnutls, "-d")
            or re.search(r"\((RPATH|RUNPATH)\)", elf(gnutls, "-d"))
            or sorted(needed(gnutls)) != sorted(needed(root / STOCK_LIB))
            or exports(gnutls) != exports(root / STOCK_LIB)):
        raise ValueError("the isolated GnuTLS ABI or link policy differs from the reviewed pair")
    fields = {name: run("modinfo", "-F", name, transport).strip()
              for name in ("name", "vermagic", "depends")}
    if fields != {"name": "algif_skcipher", "vermagic": VERMAGIC, "depends": "af_alg"}:
        raise ValueError("the transport module does not match HW1")
    module_tree = root / "lib/modules" / RELEASE
    if not (module_tree / "kernel/crypto/af_alg.ko").is_file():
        raise ValueError("the matching HW1 module tree is required")
    if list(module_tree.rglob("algif_skcipher.ko*")):
        raise ValueError("another skcipher transport is already present")

    manifest = root / "usr/share/revival/samba-cesa/SHA256SUMS"
    for chosen in (PRIVATE, PRIVATE_LIB, MODULE, str(manifest.relative_to(root))):
        destination = root / chosen
        if destination.exists() or destination.is_symlink():
            raise ValueError(f"existing package path: {chosen}")
        destination.parent.mkdir(parents=True, mode=0o755, exist_ok=True)
    for source, destination, mode in ((root / STOCK, PRIVATE, 0o755), (gnutls, PRIVATE_LIB, 0o755),
                                      (transport, MODULE, 0o644)):
        shutil.copyfile(source, root / destination)
        (root / destination).chmod(mode)

    subprocess.run([patchelf, "--add-needed", f"/{PRIVATE_LIB}", root / PRIVATE], check=True)
    if (sorted(needed(root / PRIVATE)) != sorted([*needed(root / STOCK), f"/{PRIVATE_LIB}"])
            or re.findall(r"Library runpath: .*", elf(root / PRIVATE, "-d")) != ["Library runpath: [/usr/lib/samba]"]
            or "/lib/ld-linux.so.3" not in elf(root / PRIVATE, "-l")):
        raise ValueError("private smbd has an unexpected loader contract")

    subprocess.run(["depmod", "-b", root, RELEASE], check=True)
    expected_dependency = "extra/revival/algif_skcipher.ko: kernel/crypto/af_alg.ko"
    if expected_dependency not in (module_tree / "modules.dep").read_text().splitlines():
        raise ValueError("missing transport dependency after depmod")
    if any(digest(root / name) != value for name, value in trust.items()):
        raise ValueError("a packaged or stock artifact differs from its verified input")
    manifest.write_text("".join(f"{digest(root / path)}  {path}\n" for path in (*trust, PRIVATE)))
    print(f"PASS isolated Samba ARMv5 ABI, {len(exports(gnutls))} exports, HW1 transport and dependency metadata")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "gnutls", "transport", "patchelf"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    args.root = args.root.resolve(strict=True)
    if args.root == Path("/") or not args.root.is_dir():
        parser.error("choose an offline staging directory")
    os.umask(0o022)
    install(args.root, args.gnutls, args.transport, args.patchelf)


if __name__ == "__main__":
    main()
