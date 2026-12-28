#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reduce private writer logs without exporting identifiers or images."""
import argparse
import json
from pathlib import Path

from diag_image import DIAG
from p1 import KO, P1, RAM, digest, read, require
from rescue96 import TARGETS, TEST, WRITER, ZIMAGE


def review(path):
    kit = json.loads(read(path / "kit/p1.json"))
    diag = json.loads(read(path / "diag/diag-p1.json"))
    # The composition report predates rehearsal and makes no claim on the writer.
    require(diag.pop("rescue_tested") is False, "composition report")
    kit["variants"]["DIAG-REF"] = diag
    compared = kit["variants"]
    require(len({v["note_sha256"] for v in compared.values()}) == 4, "ambiguous note")
    require(len({v["modules_dep"] for v in compared.values()}) == 1, "index")
    for tag, pin in {**KO, "DIAG-REF": DIAG}.items():
        require(compared[tag]["module"] == pin, "module changed")
        note = bytes.fromhex("040000001400000003000000474e5500" + compared[tag]["build_id"])
        require(len(note) == 36 and digest(note) == compared[tag]["note_sha256"], "note changed")
    fixtures, native = {}, {}
    for variant, pin in TARGETS.items():
        require(compared[variant]["p1"] == pin, "composition changed")
        logs = path / ("r-" + variant)
        current = json.loads(read(logs / "rescue96.json"))
        raw = read(logs / "console.log")
        lines = raw.decode(errors="replace").splitlines()
        require(current["variant"] == variant and current["variant_p1"] == pin and
                current["initial_final_p1"] == P1["REF"] and
                current["runtime"]["usb-release-rescue.arm"] == WRITER and
                current["rootfs1"] == RAM and current["original_test"] == TEST and
                current["guest_test"] == "84f07dd44c5bdf2fe3f639e2112bcfb93f4e6c0821845adcf28671c86fb32dc5" and
                current["kernel"] == ZIMAGE and current["console"] == digest(raw), "RAM writer")
        require(lines.count("PASS p1 readback, p2 contents and both GPT windows") == 2 and
                lines.count("Revival USB: release signature verification failed") == 1 and
                sum("USB partition is in use" in line for line in lines) == 2 and
                not any(line.startswith("REVIVAL_IMAGES") for line in lines), "legacy receipt")
        native[variant] = current
        if variant == "DIAG-REF":
            continue
        fixture = path / variant
        sums = {k: v for v, k in (s.split() for s in read(fixture / "inputs.sha256").decode().splitlines())}
        require(read(fixture / "SHA256SUMS").decode().splitlines() ==
                [P1["REF"] + "  incumbent.ext4", pin + "  candidate.ext4"], "images")
        require(sums["test-usb-release-rescue-qemu.py"] == TEST and sums["zImage"] == ZIMAGE and
                sums["rescue-r4.py"] == "48421c6dc45c928bdb32287a79b1c687d1e6f6ea5947a44caeb746ddfb510ef2" and
                sums["usb-release-rescue.arm"] ==
                "ebf4db61980b68f8601762d7306e0ff69ef99c2ad8f1a40aa5f860037a06c758" and
                sums["verdict.log"] ==
                "8423a7aa1b61eb8dec122590e3bde87314c2322558fab7a8a4408a288f7e360d", "fixture")
        for name in ("console.log", "rescue-r4.py", "verdict.log"):
            read(fixture / name, sums[name])
        lines = read(fixture / "console.log").decode(errors="replace").splitlines()
        require(lines.count("REVIVAL_SAMBA_FORMATS 2 2") == 2 and
                lines.count("REVIVAL_IMAGES 6.12.119 " + pin + " " + P1["REF"]) == 4 and
                lines.count("Revival USB: system SWU descriptor RSA signature failed") == 1 and
                sum("USB partition is in use" in line for line in lines) == 2, "SWU fixture")
        fixtures[variant] = dict(inputs=sums, verdict=read(fixture / "verdict.log").decode().splitlines(),
                                 rejected_rsa=1, rejected_mounted_p2=2, verified_writes=2)
    require(all(v["runtime"] == native["C4"]["runtime"] for v in native.values()), "runtime changed")
    return dict(composition=kit, rescue96=native, swu_fixture=fixtures, guest_release="6.12.119")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    print(json.dumps(review(parser.parse_args().archive), indent=2, sort_keys=True))
