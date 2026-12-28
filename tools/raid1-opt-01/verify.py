#!/usr/bin/env python3
"""Verify two independent H3 builds and link comparison, p1 and loaded-note identities."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess as sp
from build import require, sha

UTS = "6.12.119-lcd-lab-revival-direct-services"
CORE = "49d31b9489efe34fa69d70c2446d51f668d745d18bfd0eda290f3286a409247f"
ZIMAGE = "a94678e0d7991f0738a6539902b8519e9b1a46e7880d5a50ca7a2c4e23146530"


def read(path):
    return json.loads(path.read_text())


def verify(obj, first, second, kit, diag, image):
    report = read(first/"modules.json")
    require(report == read(second/"modules.json"), "build mismatch")
    require(report["inputs"]["arch/arm/boot/zImage"] == ZIMAGE, "wrong H3")
    for path, digest in report["inputs"].items():
        require(sha((obj/path).read_bytes()) == digest, path)
    symbols = {line.split()[1]: line.split()[2] for line in (obj/"Module.symvers").read_text().splitlines()}
    providers = dict(Counter(symbols[name] for name in report["imports"]))
    require(providers == {"vmlinux": 69, "drivers/md/md-mod": 23}, "unexpected providers")
    require(symbols["__bitmap_equal"] == "vmlinux", "native control")
    variants = read(kit/"p1.json")["variants"]
    variants["DIAG-REF"] = read(diag/"diag-p1.json")
    result = {"providers": providers, "p1": {}, "branches": {}}
    for key, pin in report["modules"].items():
        ko = (first/key/"raid1.ko").read_bytes()
        require(ko == (second/key/"raid1.ko").read_bytes() and pin["sha256"] == sha(ko), key)
        asm = (first/key/"raid1.S").read_text()
        require(sha(asm.encode()) == pin["asm"], key)
        if key == "REF":
            require("57e8: R_ARM_CALL\tmemcmp" in asm and "raid1_different" not in asm, key)
            continue
        body = (first/key/"predicate.S").read_text()
        require(body in asm and len(re.findall(r"\bbl\s+\w+ <raid1_different>", asm)) == 1, key)
        require(len(re.findall(r"R_ARM_CALL\s+memcmp\b", body)) == 1, key)
        if key == "C4":
            require(body.count("\teor\t") == 4 and body.count("\tldr\t") == 9, key)
        elif key == "LDMIA":
            require(len(re.findall(r"\bldm\s+r[01]!", body)) == 2 and body.count("\tcmpeq\t") == 3, key)
        elif key == "BITMAP":
            require("R_ARM_CALL\t__bitmap_equal" in body, key)
        result["branches"][key] = body.splitlines()
    for key, spec in variants.items():
        p1 = image if key == "REF" else (diag if key == "DIAG-REF" else kit)/(key+".ext4")
        require(p1.is_file() and sha(p1.read_bytes()) == spec["p1"], key+" image")
        def cat(path):
            return sp.check_output(["debugfs", "-R", f"cat /lib/modules/{UTS}/"+path, p1], stderr=sp.PIPE)
        ko = cat("kernel/drivers/md/raid1.ko")
        require(sha(ko) == spec["module"], key+" file")
        require(sha(cat("kernel/drivers/md/md-mod.ko")) == CORE, key+" MD")
        require(sha(cat("modules.dep")) == spec["modules_dep"], key+" dep")
        note = bytes.fromhex("040000001400000003000000474e5500"+spec["build_id"])
        require(sha(note) == spec["note_sha256"] and ko.count(note) == 1, key+" note")
        if key != "DIAG-REF":
            require(ko == (first/key/"raid1.ko").read_bytes(), key+" binary")
        result["p1"][key] = {"module": sha(ko), "loaded_note_expected": sha(note), "p1": spec["p1"]}
    require(len({x["loaded_note_expected"] for x in result["p1"].values()}) == 4, "ambiguous")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("obj", "first", "second", "kit", "diag", "image"):
        parser.add_argument(key, type=Path)
    print(json.dumps(verify(**vars(parser.parse_args())), indent=2, sort_keys=True))
