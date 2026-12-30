# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a private GROW512 pair. Never update p1, flash, or a previous kit."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from packra.audit import COMMON, FILES, KERNEL, PREFIX, ROOT, SEAL, check, digest, read_pair
from packra.package_ra import tools

NAME = b"Revival 1.91 DIAG v3-TX-RA-512"
PROFILE = "v3-tx-ra-512"
RAW_SEAL = "e0384d16780982c075a1a0b5c9349fb93acdfd155c23c9f210d6e2398ebc3f53"
FINAL_SEAL = "bc4eb77a5571948c287a6b227961d13d7effa6f0659fb4454b19aea9ae48f0dc"
MAC = "obj/drivers/net/ethernet/marvell/mv643xx_eth.o"
ZIMAGE = "obj/arch/arm/boot/zImage"
RA_SOURCE = "3044a62d153066540ec0888c3f0d3ec6de8784b14d81b7b89be14ea4c21dad83"
NOTES = "4775708f423438f196f7f703d5230c5980a2d6c6eb9cc9b68f766650ea15ed9e"


def blob(report):
    return (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()


def header(payload):
    raw = struct.pack(">7I4B32s", 0x27051956, 0, 0, len(payload),
                      0x4000000, 0x4000000, zlib.crc32(payload), 5, 2, 2, 0, NAME)
    return raw[:4] + struct.pack(">I", zlib.crc32(raw)) + raw[8:]


def verify_metadata(old, report):
    check(all(old[k] == report[k] for k in COMMON), "ABI or H3 return changed")
    check(report["installed"] is False and report["signed_for_device"] is False, "offline")
    check(report["artifacts"][MAC] == old["artifacts"][MAC], "Ethernet")
    check(report["artifacts"]["notes"] == NOTES != old["artifacts"]["notes"], "kernel notes")
    check(report["artifacts"][ZIMAGE] != old["artifacts"][ZIMAGE], "same payload as 1024")


def verify_image(image, report):
    payload = image[64:]
    check(image[:64] == header(payload), "CRC, label or payload")
    start, end = struct.unpack_from("<II", payload, 40)
    size = end - start
    check(0 < size < len(payload) and size % 8 == 0, "alignment")
    check(digest(payload[:size]) == report["artifacts"][ZIMAGE], "zImage")
    check(digest(payload[size:]) == report["dtb"], "SATA-01B")
    check(len(image) == report["image_B"] == PREFIX - report["prefix_free_B"], "prefix")
    check(digest(image.ljust(PREFIX, b"\xff")) == report["forward_prefix"], "padding")


def package(candidate, lab, work, output):
    tx = tools(candidate)
    v2, pair, nor = (tx[k] for k in ("V2", "PAIR", "NOR"))
    archive = lab / "diag-v3/c/tx-ra-final"
    stock = lab / "eth-06/a/napi96"
    path = SimpleNamespace(base=lab / "hr-softirq-01/a/base", first=work / "target",
                           second=work / "replica", stock=stock / "kit/pair-forward",
                           p1=lab / "opt-02-phy/a/p1/combined/candidate.ext4",
                           dtb=stock / "dtb-a/H3-01B.dtb")
    check(not output.exists() and not output.is_symlink(), "new output only")
    for source in (archive, path.base, path.first, path.second, stock, path.p1.parent):
        check(not output.resolve().is_relative_to(source.resolve()), "immutable source")
    old_files, old = read_pair(archive, SEAL)
    for build in (path.first, path.second):
        check(digest((build / "src/mm/readahead.c").read_bytes()) == RA_SOURCE, "RA source")
        check(digest((build / "notes").read_bytes()) == NOTES, "notes pin")
    with tempfile.TemporaryDirectory(dir=work, prefix="pack-") as tmp:
        path.output = Path(tmp) / "raw"
        with contextlib.redirect_stdout(sys.stderr):
            report = v2["build"](path)
            replica, _ = v2["make_image"](path.second, path.dtb.read_bytes(), True)
        verify_metadata(old, report)
        check(digest(blob(report)) == RAW_SEAL, "unlabelled pair")
        raw = (path.output / "forward" / KERNEL).read_bytes()
        check(replica == raw and digest(raw) == report["uImage"], "independent build")
        payload, load, entry = nor["payload"](raw, 2, 0)
        check(load == entry == nor["Z_ENTRY"] and
              raw == nor["legacy"](payload, 2, 0, load, b"Revival HR-SOFTIRQ-01 DIAG v2"), "source")
        named = nor["legacy"](payload, 2, 0, load, NAME)
        check(named[64:] == raw[64:] and named[8:32] == raw[8:32], "header only")
        back, ram = old_files["return/" + KERNEL], old_files["return/" + ROOT]
        pins = v2["transition"](named, back, ram, path.dtb.read_bytes())
        check(pins[1] == old["return_prefix"], "H3 prefix")
        report.update(profile=PROFILE, comparison_manifest_sha256=SEAL, ra_source_sha256=RA_SOURCE,
                      input_manifest_sha256=digest(blob(report)), uImage=digest(named),
                      forward_prefix=pins[0])
        verify_image(named, report)
        output.mkdir(mode=0o700)
        report["forward"] = pair["emit"](output / "forward", named, ram)
        check(pair["emit"](output / "return", back, ram) == old["rollback"], "H3")
        with (output / "diag.json").open("xb") as f:
            f.write(blob(report))
    seal = digest(blob(report))
    check(seal == FINAL_SEAL, "named pair")
    files, _ = read_pair(output, seal)
    verify_image(files["forward/" + KERNEL], report)
    for side, expected in zip(("forward", "return"), pins, strict=True):
        prefix, init = v2["KIT"]["rescue_pair"](output / side, len(ram))
        check(digest(prefix) == expected and init == ram, "pair readback")
    check(all(files[k] == old_files[k] for k in FILES
              if k.startswith("return/") or k.endswith(ROOT)), "H3 and RootFS1")
    check(read_pair(archive, SEAL)[0] == old_files, "preserve original")
    return dict(receipt=seal, profile=PROFILE, label=NAME.decode(), forward=report["forward"],
                uImage=report["uImage"], prefix_ff=pins[0], prefix_00=digest(named.ljust(PREFIX, b"\0")),
                prefix_free_B=report["prefix_free_B"], rollback=report["rollback"], notes=NOTES,
                modules_digest=report["modules_digest"], p1=report["p1"], old=SEAL,
                ra_source_sha256=RA_SOURCE, zImage=report["artifacts"][ZIMAGE],
                ethernet=report["artifacts"][MAC], dtb=report["dtb"], rootfs=report["rootfs"],
                image_B=len(named), header_crc32=named[4:8].hex(), data_crc32=named[24:28].hex(),
                builds=2, signed_for_device=False,
                installed=False, physical_authorization=False)


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("candidate", "lab", "work", "output"):
        cli.add_argument(arg, type=Path)
    print(json.dumps(package(**vars(cli.parse_args())), indent=2, sort_keys=True))
