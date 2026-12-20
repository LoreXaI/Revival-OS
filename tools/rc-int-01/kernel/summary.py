#!/usr/bin/env python3
"""Public facts from two private builds and the named pairing reports."""
import json
from pathlib import Path
import re
import sys

from bundle import RELEASE, SIDE, data, digest, need, read_p1, sha


def checks(folder):
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    return {str(p.relative_to(folder)):sha(p) for p in files}


def provider(roots, label, expected):
    p1 = roots/(label+".ext4")
    need(sha(p1) == expected, label+" digest")
    directory = "lib/modules/"+RELEASE+"/"
    transport = directory+"extra/revival/algif_skcipher.ko"
    result = {}
    for service, pin, size in (
        ("samba-cesa", "3e84260d95d048064e600ebcef411ad17435a6a88c0e96e9f6f8a10df8a3c57c", 7),
        ("samba-s1", "c57a802c24ec35af83e721c57fa4a34f896c202a478ec6566cef3bde52ca78a4", 8),
    ):
        if service == "samba-s1" and label != "S1":
            continue
        manifest = read_p1(p1,"usr/share/revival/"+service+"/SHA256SUMS")
        need(digest(manifest) == pin, service+" manifest")
        entries = {}
        for line in manifest.decode("ascii").splitlines():
            checksum, item = line.split()
            need(item not in entries and re.fullmatch("[0-9a-f]{64}", checksum), "bad entry")
            need(digest(read_p1(p1,item)) == checksum, item)
            entries[item] = checksum
        need(len(entries) == size, service+" entry count")
        result[service] = dict(manifest=pin, verified=size)
        if service == "samba-cesa":
            need([i for i in entries if i.startswith(directory)] == [transport], "transport")
            result["algif_skcipher"] = entries[transport]
    for name in ("kernel/drivers/crypto/marvell/cesa/marvell-cesa.ko", "kernel/crypto/af_alg.ko"):
        result[Path(name).stem] = digest(read_p1(p1,directory+name))
    need(sha(p1) == expected, "media drift")
    return result


def summarize(first, second, matrix, bad, roots):
    report = data(matrix)
    rejected = data(bad)
    failures = {(row["profile"], row["root"]) for row in report["rejected"]
                if row["reason"] == "p1 kernel/modules mismatch"}
    need(report["physical"] is False and report["boot"] == "static only", "unexpected test scope")
    need(len(report["rejected"]) == 4 and failures == {
        ("X0", "X1"), ("X1", "X0"), ("X1", "S0"), ("R0", "X0")
    }, "wrong negative pairs")
    need(set(rejected) == {"wrong_dtb", "wrong_load", "wrong_rootfs", "header_crc", "payload_crc"},
         "wrong negative boot suite")
    expected = {(p, r) for p in ("R0", "ETH-H", "R1") for r in ("S0", "S1")}
    expected.update((s, s) for s in SIDE)
    passed = {(row["kernel"], row["root"]) for row in report["passed"]}
    need(len(report["passed"]) == len(passed) and passed == expected, "wrong target matrix")
    bundle = {}
    for key in ("R0","ETH-H","R1",*SIDE):
        a,b = first/key,second/key
        need(checks(a)==checks(b), key+" non-identical replay")
        row = data(a/"receipt.json")
        need(row["profile"] == key and not row["loop"] and not row["physical"],key)
        fields = ("config","zimage","wrapper","wrapper_bytes","prefix_margin","slot_margin",
                  "notes","md","index","module_set","ethernet")
        bundle[key] = {f:row[f] for f in fields}
        bundle[key]["replayed_files"] = len(checks(a))
        bundle[key]["zimage_bytes"] = (a/"zImage").stat().st_size
    checksums = {}
    for positive in report["passed"]:
        label = positive["root"]
        need(checksums.setdefault(label,positive["p1"]) == positive["p1"], label)
        key = positive["kernel"]
        need(positive["files"] == 63 and positive["notes"] == bundle[key]["notes"] and
             positive["wrapper"] == bundle[key]["wrapper"] and
             positive["firmware_manifest"] == sha(first/key/"SHA256SUMS"), "pair provenance")
    verified = {k:provider(roots,k,v) for k,v in checksums.items()}
    return dict(p1_readback=verified, campaign="RC-INT-01 v2", domain="ARM cross-build, static checks",
                candidate="71e19781e4201df817714b7ea17e2b5a3f271e82",
                clean_replay="1586f2257b381db4148c8fdb7c76ec078387f61d",
                release=RELEASE, profiles=bundle, boot_rejections=rejected,
                pair_report=report, loop_driver=False, physical=False,
                matrix_sha256=sha(matrix), boot_negative_sha256=sha(bad))


if __name__ == "__main__":
    print(json.dumps(summarize(*map(Path,sys.argv[1:])), indent=2, sort_keys=True))
