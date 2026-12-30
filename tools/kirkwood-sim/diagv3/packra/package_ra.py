# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a uniquely labelled TX-RA pair from the attested private kit only."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy

SOURCE = "fe802db15776bf40fefceef58d24a8b8a7d40762e306219981c9b1675fbf07f0"
NOTES = "97e94d94e631728f71a1dd82d360ce63c26d84d3db1a975d0444291b11f91446"
NAME = b"Revival 1.91 DIAG v3-TX-RA"
SCRIPTS = {
    "kernel/hr-softirq-01/package_tx.py": "241aa6134b8c669c818bb48c6a84060a31bf1500f0d707a6a7b76773f7b61a5e",
    "kernel/hr-softirq-01/package.py": "0b619d7e1d331a3c779b540e3769ae8bb5955d6c66e6d2861e980e1f012aff21",
    "kernel/candidate-191/pair.py": "d7fadea038f5cba89d8bd6a11d3ec83780625909886a24475269974a47400949",
    "kit/preflight-nor.py": "5f7c9ec36f4d8d6450d95b33085a23279cad748ed4d296e3f759562246060cbf",
    "recovery/nor-lab/simulate.py": "9355a8d1a683deda998bf8758d9eb43a80e946de0fa920b8a9fee8f6136b9b76",
    "recovery/phase4/check_ram_map.py": "90dadd6f960235643e2c62e0ec68cfa63c4d7b236b35927a70c9b06c6e5b18f6",
    "buildroot/full-system/direct-rootfs1/pack.py": "efcdc3ef82b63b8f7355852768885ed2dfe283381e915d5e2e15c2641ebc3537",
    "buildroot/full-system/usb-release-update.py": "d6e48b725c0fcb9bcb60a2a7be3f3d295bc2d7cfabdd1b6d6030d0e52fa651a6",
}


def tools(root):
    for rel, expected in SCRIPTS.items():
        path = root / rel
        if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(rel)
    return runpy.run_path(str(root / "kernel/hr-softirq-01/package_tx.py"))


def package(tx, source, dtb_file, output):
    v2, pair, kit, nor = (tx[k] for k in ("V2", "PAIR", "KIT", "NOR"))
    read, digest, require = (tx[k] for k in ("read", "digest", "require"))
    require(not output.resolve().is_relative_to(source.resolve()), "immutable source")
    result = json.loads(read(source / "diag.json", SOURCE))
    require(result["schema"] == 2 and result["installed"] is False and
            result["signed_for_device"] is False and
            result["artifacts"]["notes"] == NOTES and result["return_notes"] == v2["BASE"]["notes"]
            and result["config"] == v2["CONFIG"] and result["symvers"] == v2["SYMVERS"]
            and result["modules_digest"] == v2["MODULES"] and result["compared_modules"] == 50
            and result["p1"] == result["return_p1"] == v2["P1"] and result["dtb"] == v2["DTB"]
            and result["rootfs"] == v2["RAM"] and result["rollback"] == v2["RETURN"], "TX-RA identity")
    dtb = read(dtb_file, v2["DTB"])
    ram = read(source / "forward" / pair["INIT"], v2["RAM"])
    image = read(source / "forward" / pair["KERNEL"], result["uImage"])
    back = read(source / "return" / pair["KERNEL"], v2["IMAGE"])
    for directory, key, kernel in (("forward", "forward", image), ("return", "rollback", back)):
        read(source / directory / "SHA256SUMS", result[key])
        require(kit["rescue_pair"](source / directory, len(ram)) ==
                (kernel.ljust(kit["KERNEL_PREFIX"], b"\xff"), ram), "source pair")
    data, load, entry = nor["payload"](image, 2, 0)
    offset = nor["check_dtb"](data, dtb)
    require(digest(data[:offset]) == result["artifacts"]["obj/arch/arm/boot/zImage"], "zImage")
    require(load == entry == nor["Z_ENTRY"] and
            image == nor["legacy"](data, 2, 0, load, b"Revival HR-SOFTIRQ-01 DIAG v2"), "source label")
    named = nor["legacy"](data, 2, 0, load, NAME)
    require(nor["payload"](named, 2, 0) == (data, load, entry) and
            named[:4] == image[:4] and named[8:32] == image[8:32] and named[64:] == image[64:]
            and named[32:64].rstrip(b"\0") == NAME, "header only")
    pins = v2["transition"](named, back, ram, dtb)
    output.mkdir(mode=0o700)
    for folder, kernel, pin in zip(("forward", "return"), (named, back), pins, strict=True):
        seal = pair["emit"](output / folder, kernel, ram)
        prefix, init = kit["rescue_pair"](output / folder, len(ram))
        require(digest(prefix) == pin and init == ram, "destination pair")
        if folder == "forward":
            result.update(forward=seal, forward_prefix=pin, uImage=digest(named))
        else:
            require(seal == result["rollback"] and pin == result["return_prefix"], "H3 return")
    result.update(profile="v3-tx-ra", input_manifest_sha256=SOURCE)
    blob = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    with (output / "diag.json").open("xb") as stream:
        stream.write(blob)
    return digest(blob)


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("candidate", "source", "dtb", "output"):
        cli.add_argument(key, type=Path)
    args = cli.parse_args()
    print(package(tools(args.candidate), args.source, args.dtb, args.output))
