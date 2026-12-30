#!/usr/bin/env python3
"""Identify only the reviewed TX build in the legacy U-Boot header, offline."""
import argparse
import json
import os
from pathlib import Path
import runpy

V2 = runpy.run_path(str(Path(__file__).with_name("package.py")))
PAIR, KIT, NOR = (V2[key] for key in ("PAIR", "KIT", "NOR"))
read, digest, require = (V2[key] for key in ("read", "digest", "require"))
SOURCE = "bdd81c717287266fc8c6c30c7bb8c2d60c318fdb435aed14a3873d8ee0437201"
NOTES = "7fdcfd28242f9e858227f75bd106c5b85840036ea6fc3314fe2d58d68cd251bd"
NAME = b"Revival 1.91 DIAG v3-TX"


def identify(image):
    data, load, entry = NOR["payload"](image, 2, 0)
    require(load == entry == NOR["Z_ENTRY"] and
            image == NOR["legacy"](data, 2, 0, load, b"Revival HR-SOFTIRQ-01 DIAG v2"),
            "unexpected original header")
    named = NOR["legacy"](data, 2, 0, load, NAME)
    require(NOR["payload"](named, 2, 0) == (data, load, entry) and
            image[:4] == named[:4] and image[8:32] == named[8:32] and
            image[64:] == named[64:] and named[32:64].rstrip(b"\0") == NAME,
            "only header CRC and name may change")
    return named


def package(source, output):
    result = json.loads(read(source / "diag.json", SOURCE))
    require(result["artifacts"]["notes"] == NOTES and result["rollback"] == V2["RETURN"] and
            result["dtb"] == V2["DTB"] and result["p1"] == result["return_p1"] == V2["P1"],
            "TX identity")
    ram = read(source / "forward" / PAIR["INIT"], V2["RAM"])
    image = read(source / "forward" / PAIR["KERNEL"], result["uImage"])
    back = read(source / "return" / PAIR["KERNEL"], V2["IMAGE"])
    for directory, key, kernel in (("forward", "forward", image), ("return", "rollback", back)):
        read(source / directory / "SHA256SUMS", result[key])
        require(KIT["rescue_pair"](source / directory, len(ram)) ==
                (kernel.ljust(KIT["KERNEL_PREFIX"], b"\xff"), ram), "source pair")
    named = identify(image)
    output.mkdir(mode=0o700)
    for directory, key, kernel in (("forward", "forward", named), ("return", "rollback", back)):
        seal = PAIR["emit"](output / directory, kernel, ram)
        prefix, init = KIT["rescue_pair"](output / directory, len(ram))
        require(prefix == kernel.ljust(KIT["KERNEL_PREFIX"], b"\xff") and init == ram,
                "destination pair")
        if key == "forward":
            result.update(forward=seal, forward_prefix=digest(prefix), uImage=digest(named))
        else:
            require(seal == result[key] and digest(prefix) == result["return_prefix"], "H3 return")
    result.update(profile="v3-tx", input_manifest_sha256=SOURCE)
    blob = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    with (output / "diag.json").open("xb") as stream:
        stream.write(blob)
    return digest(blob)


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    print(package(args.source, args.output))
