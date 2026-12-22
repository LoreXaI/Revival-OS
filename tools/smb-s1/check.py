#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the public S1 replay receipts without requiring target binaries."""
import csv
from pathlib import Path
import sys


def require(condition, label):
    if not condition:
        raise ValueError(f"mismatch: {label}")


def check(root, direct=False, socket=False):
    def gathered(n):
        if not direct or n <= 131072:
            return n
        return 122816 + ((n - 122816) % 122880 if n % 16 else 0)

    # RC-INT-01 receipts predate the two AF_ALG accept failure cases.
    errors = root / "accept-errors.csv"
    manifest = root / "results.sha256"
    if errors.exists() or not manifest.exists() or errors.name in manifest.read_text():
        require(errors.read_text().splitlines() == [
            "accept,send,recv,close,cbc,ecb,workspace_wipe_B,result",
            "1,0,0,2,0,0,122912,decline",
            "2,69,69,3,69,0,122912,discard" if socket else "2,1,1,3,1,0,122912,discard",
        ], "first and second AF_ALG accept failures")
    bindings = (root / "bindings.txt").read_text().splitlines()
    s1 = "/usr/lib/revival/samba-s1/tx.so"
    ccm = "/usr/lib/revival/samba-cesa/libgnutls.so.30"
    cli = "/usr/lib/samba/libcli-smb-common-private-samba.so"
    base = "/usr/lib/samba/libsmbd-base-private-samba.so"
    g = "gnutls_aead_cipher_encryptv2' [GNUTLS_3_6_10]"
    tx = "smb2_signing_encrypt_pdu' [SAMBA_4.22.11_PRIVATE_SAMBA]"
    expected = [(cli, s1, tx), (cli, s1, g), (base, s1, tx), (s1, cli, tx), (s1, ccm, g)]
    require(len(bindings) == len(expected), "number of loader bindings")
    for caller, callee, symbol in expected:
        require(any(f"file {caller} [0] to {callee} [0]" in b and b.endswith(symbol)
                    for b in bindings), f"{caller} → {callee}, {symbol}")
    with (root / "checks.csv").open() as stream:
        checks = list(csv.reader(stream))[1:]
    require(len(checks) == 3, "three core runs")
    require([x[:2] for x in checks] == [["host", "nettle"], ["host", "host-aesni"],
                                         ["arm926", "nettle"]], "provider order")
    for row in checks:
        require(list(map(int, row[2:])) == [122880, 2, 30, 19, 6, 122864, 8388687,
                                             8388688, 122912, 192 if socket else 184], row[:2])
    batch = 122880
    sizes = [81, 95, 96, 97, 122815, 122816, 122817, 122863, 122864, 122865,
             122879, 122880, 122881, 122960, 131071, 131072, 131073, 131152,
             262224, 245695, 245696, 245697, 245743, 245744, 245745,
             245759, 245760, 245761, 8388687, 8388688]
    for path in ("host.csv", "host-afalg.csv", "arm.csv"):
        with (root / path).open() as stream:
            records = list(csv.reader(stream))[1:]
        require(len(records) == len(sizes), path)
        for row, n in zip(records, sizes):
            route = "read" if n > 131072 else "core"
            require(row[:3] == [str(batch), str(n), route], (path, n, "entry"))
            padded = (n + 15) // 16 * 16
            cbc, ecb = padded + 64, padded + 16
            a, b = (cbc + batch - 1) // batch, (ecb + batch - 1) // batch
            expected = [a, b, cbc, ecb, min(batch, cbc), gathered(n), n, 122912, min(batch, cbc),
                        min(batch, ecb), cbc - batch*(a-1), ecb - batch*(b-1)]
            counts = [6, 2, a+b, a+b, 4] if socket else [6, a+b, a+b, a+b, a+b+2]
            expected.extend(counts if path == "host-afalg.csv" else [0]*5)
            require(list(map(int, row[3:])) == expected, (path, n, "batch accounting"))
    for mode in ("regular", "fixture", "nomem", "abort"):
        with (root / f"{mode}.csv").open() as stream:
            records = list(csv.reader(stream))
        if mode == "abort":
            require(records == [f"discard,1048656,-40,9,2,1048720,245760,122880,{gathered(1048656)},122864,122912".split(",")],
                    "withdraw after partial TX")
            continue
        data = "fixture" if mode == "fixture" else "decline"
        routes = ["small"]*5 + [data]*4 + ["layout", "shape", "shape", "control",
                 "cipher", "cipher", "layout"] + ["small"]*3 + [data]
        lengths = [81, 65616, 122960, 131071, 131072, 131073, 163839, 163840, 163841,
                   131160, 131220, 131152, 131152, 131152, 131152, 8388689,
                   122960, 122960, 122960, 8388688]
        require(len(records) == len(routes), mode)
        for i, (row, route, n) in enumerate(zip(records, routes, lengths)):
            require(row[:2] == [route, str(n)], (mode, i, "routing"))
            rc = -25 if 16 <= i <= 18 else 0
            stats = [0]*8
            if route == "fixture":
                padded = (n + 15) // 16 * 16
                cbc, ecb = padded + 64, padded + 16
                stats = [(cbc+122879)//122880, (ecb+122879)//122880, cbc, ecb,
                         122880, gathered(n), n, 122912]
            if route == "decline" and mode == "regular":
                stats[-1] = 122912
            require(list(map(int, row[2:])) == [rc, *stats], (mode, i, "result"))
    print("PASS S1 loader, core receipts, ABI, fallback and discard")


if __name__ == "__main__":
    from argparse import ArgumentParser
    parser = ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--socket", action="store_true")
    parser.add_argument("--direct", action="store_true")
    args = parser.parse_args()
    check(args.directory, args.direct, args.socket)
