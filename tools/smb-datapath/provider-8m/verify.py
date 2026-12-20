# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the archived r4 selector. No target, socket or crypto calls."""
import argparse
import hashlib
import itertools
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CESA = ROOT / "cesa"
GENERATOR = CESA / "smb-ccm-transform-lab/prepare.py"
OPTIONS = ("hardware-only", "guard-contention", "optimized-ccm", "nettle-decrypt")
R4 = (True, True, True, False)
ARCHIVED = "94c712926e56fb6327ff4b25bae0eeb37a94cd67f7b8b8bdf0fcb15f0282252c"


def check(ok, label):
    if not ok:
        raise SystemExit(f"unexpected result for {label}")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_build(replay):
    provider = ROOT / "docs/evidence/v1.91-rc1/tools/smb-datapath/provider"
    result = subprocess.check_output(["bash", provider / "check-c2.sh"])
    check(result == (provider / "c2.txt").read_bytes(), "C2 audit")
    lib = replay / "root/usr/lib"
    gnutls = lib / "revival/samba-cesa/libgnutls.so.30"
    tx = replay / "tx-buffers.arm.so"
    for path, expected in (
        (replay / "smbd", "c1782d08c9a0ff5915cc8f9949c0b96e775d324c6c03f0eb0354ff45001bf564"),
        (replay / "smb2_signing.h", "e767f4fa213ed0409e46434920bb78ee34bb66baebd921145a2f8c25aed8ccca"),
        (lib / "samba/libcli-smb-common-private-samba.so",
         "0b0b5db34845c59d5842d41d644572bedae8e763a594e7512b360d47bce50bd7"),
        (lib / "samba/libsmbd-base-private-samba.so",
         "fd14504c3d48974f21ec6f07a1c6c0a121f76fed7fff70b58a15863112cee8e4"),
        (gnutls, "6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4"),
        (lib / "libnettle.so.8.10", "1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8"),
        (tx, "c599541dccef6dc73c01e6239ce5703c5cdaae8af41ecdcc4acba45aa5b7f8bd"),
    ):
        check(digest(path) == expected, path.name)
    for path, expected in (
        (gnutls, {"encrypt_message", "decrypt_message"}),
        (tx, {"aes128_" + suffix for suffix in ("set_key", "set_nonce", "update", "encrypt", "digest")}),
    ):
        lines = subprocess.check_output(["readelf", "-Ws", path], text=True)
        symbols = {row[7].split("@")[0] for row in map(str.split, lines.splitlines())
                   if len(row) >= 8 and row[6] == "UND" and row[7].startswith("nettle_ccm_")}
        check(symbols == {"nettle_ccm_" + name for name in expected}, path.name + " imports")


def profiles(source, archive, tmp):
    check(digest(GENERATOR) == "6905eb1cb62ed4963e46aa4a9ce1f373a41a749a9a6bb6a30cbbb5ff7790978a",
          "prepare.py")
    check(digest(CESA / "src/ccm-batch-fixture.c") ==
          "d86de7d70319dcc89dfc24e81961c9e2b4ba6566bfe404edab9024fee7cbcd39", "fixture")
    check(digest(archive) == ARCHIVED, "archived cipher.c")
    selectors = set()
    rows = [",".join((*OPTIONS, "r4", "cipher_sha256"))]
    for flags in itertools.product((False, True), repeat=4):
        hardware, guarded, optimized, decrypt = flags
        if decrypt and not optimized:
            continue
        options = ["--" + name for name, enabled in zip(OPTIONS, flags) if enabled]
        generated = tmp / "cipher.c"
        subprocess.run([sys.executable, "-B", GENERATOR, source, generated, *options], check=True)
        code = generated.read_text()
        check((digest(generated) == ARCHIVED) == (flags == R4), options)
        check(('!strcmp(mode, "fixture")' not in code) == hardware, options)
        check(("ccm_lab_trylock(" in code) == guarded, options)
        check(("memxor3(output," in code) == optimized, options)
        check(("memxor3(private_plain," in code) == decrypt, options)
        check('.salg_type = "skcipher"' in code and '.salg_type = "aead"' not in code, options)
        tx = code.split("static int wrap_nettle_cipher_aead_encrypt(", 1)[1]
        check(tx.index("if (ccm_lab_shape(") < tx.index("seal(&pair,") <
              tx.index("ctx->cipher->aead_encrypt("), options)
        enum = next(line for line in code.splitlines() if line.startswith("enum { BLOCK"))
        start = code.index("static bool ccm_lab_shape(")
        end = code.index("static int wrap_nettle_cipher_setkey(", start)
        selectors.add(enum + "\n" + code[start:end])
        row = [str(int(b)) for b in (*flags, flags == R4)]
        rows.append(",".join([*row, digest(generated)]))
    check(len(selectors) == 1 and len(rows) == 13, "common predicate")
    (tmp / "shape.inc").write_text(selectors.pop())
    return "\n".join(rows) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("archived_cipher", type=Path)
    args = parser.parse_args()
    if not os.getenv("C2") or not os.getenv("REPLAY"):
        parser.error("set C2 and REPLAY to the archived input directories")
    audit_build(Path(os.environ["REPLAY"]))
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        rows = profiles(args.upstream, args.archived_cipher, tmp)
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", tmp,
                        HERE / "shape.c", "-o", tmp / "shape"], check=True)
        results = subprocess.check_output([tmp / "shape"], text=True)
        check(rows == (HERE / "profiles.csv").read_text(), "profiles.csv")
        check(results == (HERE / "shape.csv").read_text(), "shape.csv")
    print("OK C2, r4 ELF, 12 profiles, shared selector and boundary checks")


if __name__ == "__main__":
    main()
