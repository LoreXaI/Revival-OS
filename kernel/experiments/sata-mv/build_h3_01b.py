#!/usr/bin/env python3
"""Build a private experimental H3 SATA-01B pair, never install or flash it."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile

import check_dt as dt
import compare_855017 as test

# Pin the qualified reference. No per-machine identity data in this script.
PINS = {
    "zImage": "2f75e1e13ab658aad9e11211d98b3ce45f85730a00e8546495d586c24a38e50f",
    ".config": "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06",
    "notes": "9ce679ae4df0c0a17b2d8946589cc843e12a625c8c52ed77a16dbae2bb9fd7b7",
    "mv643xx_eth.o": "ec2da70490dd3e97508f5230b799f371b9983ebf0ff86177cd1e7cedab1edc49",
    "Module.symvers": "daf240c89b4283916ac8cb6ac37858da63297f35cbfb91575d5b1247d50cf9fb",
}
PATCH = "4790c1bb3053e47a63969d5eb73445cbb1c5a41f2a4004e48b2b0cd2ec10d673"
LCD_B = "4cd20a5f3b7e7d03876eb34c099ade1ddfc82138ed5e126b1df8942de2a8130a"
KERNEL = "revival-direct.uImage"
ROOTFS = "RootFS1-stock.bin"


def digest(data):
    return sha256(data).hexdigest()


def read(path, limit):
    dt.require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit,
               "expected bounded regular input")
    return path.read_bytes()


def macs(work, data, values):
    f = work / "identity.dtb"
    f.write_bytes(data)
    original = []
    for i, ge in enumerate((dt.SOC + "ethernet-controller@72000", dt.GE1)):
        node = ge + f"/ethernet{i}-port@0"
        prop = "local-mac-address"
        parts = dt.run("fdtget", "-t", "bx", f, node, prop, text=True).split()
        raw = bytes(int(x, 16) for x in parts)
        dt.require(len(raw) == 6 and any(raw) and not raw[0] & 1, "invalid interface")
        original.append(raw)
        dt.run("fdtput", "-t", "bx", f, node, prop, *(f"{x:x}" for x in values[i]))
    dt.require(original[0] != original[1], "duplicate address")
    return f.read_bytes(), original


def build(src, h3, work):
    manifest = read(h3 / "SHA256SUMS", 65536)
    dt.require(digest(manifest) == "25c6c51f764bbdff462937d08a42f11d090138c166557117980a39ad8a4dc340",
               "unqualified H3 manifest")
    for line in manifest.decode("ascii").splitlines():
        expected, name = line.split(maxsplit=1)
        dt.require(digest(read(h3 / name, 12 << 20)) == expected, "H3 input " + name)
    for name, pin in PINS.items():
        dt.require(digest(read(h3 / name, 4 << 20)) == pin, "unexpected H3 " + name)
    image = read(h3 / "pair" / KERNEL, 7 * dt.NOR["SECTOR"])
    root = read(h3 / "pair" / ROOTFS, 9 << 20)
    dt.require(len(root) == 9 << 20 and digest(root) ==
               "8c0fe2a5822c8911756de5d0f048e3ca6d54ffce3737d01d7be2ed55da460f9a",
               "wrong H3 RootFS1")
    body, load, entry = dt.NOR["payload"](image, 2, 0)
    z = (h3 / "zImage").read_bytes()
    dt.require(load == entry == 0x04000000 and body.startswith(z)
               and len(body)+64 == len(image), "H3 handoff")
    synthetic = [bytes([2, 0, 0, 0, 0, i]) for i in (1, 2)]
    masked, addresses = macs(work, body[len(z):], synthetic)
    dt.require(digest(masked) == dt.LCD, "unexpected board DTB")
    dt.require(digest(test.B.read_bytes()) == PATCH, "unexpected experiment")
    tree = work / dt.DTS
    tree.mkdir(parents=True)
    for name in (dt.BOARD.name, "kirkwood.dtsi", "kirkwood-6282.dtsi",
                 "kirkwood-ts219.dtsi", "kirkwood-ts419.dtsi"):
        shutil.copyfile(src / dt.DTS / name, tree / name)

    def compile_board():
        return dt.compile_dtb(dt.run("cpp", "-nostdinc", "-I", src / "scripts/dtc/include-prefixes",
                                     "-undef", "-D__DTS__", "-x", "assembler-with-cpp",
                                     "-P", work / dt.BOARD))

    dt.require(digest(compile_board()) == dt.BASE, "wrong base")
    dt.run("patch", "--batch", "--forward", "--fuzz=0", "-p1", "-i", test.B, cwd=work)
    proposal = dt.lcd(work, compile_board(), (h3 / ".config").read_text())
    dt.require(digest(proposal) == LCD_B, "unqualified DTB")
    path = work / "proposal.dtb"
    path.write_bytes(proposal)
    test.verify(path, "01B", [test.PINS + f"pmx-ts419-sata{i}-act" for i in range(2)])
    dtb, _ = macs(work, proposal, addresses)
    normalized, stored = macs(work, dtb, synthetic)
    dt.require(normalized == proposal and stored == addresses, "interface mismatch")
    wrapper = dt.NOR["legacy"](z + dtb, 2, 0, load, b"Revival Kirkwood direct")
    dt.require((len(wrapper), 7 * dt.NOR["SECTOR"] - len(wrapper)) == test.footprint(z, proposal)
               and dt.NOR["payload"](wrapper, 2, 0) == (z + dtb, load, entry), "wrapper")
    return {KERNEL: wrapper, ROOTFS: root}, dtb, (work / dt.BOARD).read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "h3", "new_private_dir"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        files, dtb, dts = build(args.source.resolve(), args.h3, Path(tmp))
    dest = args.new_private_dir
    dest.mkdir(mode=0o700)
    (dest / "H3-control.dtb").write_bytes(read(args.h3 / "pair" / KERNEL, 7 * dt.NOR["SECTOR"])[-11692:])
    pair = dest / "pair"
    pair.mkdir(mode=0o700)
    (dest / dt.BOARD.name).write_bytes(dts)
    (dest / "H3-01B.dtb").write_bytes(dtb)
    for name, data in files.items():
        (pair / name).write_bytes(data)
        dt.require((pair / name).read_bytes() == data, "readback")
    hashes = {n: digest(b) for n, b in files.items()}
    (pair / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for n,h in hashes.items()))
    receipt = dict(profile="H3-01B", physical=False, release=False, inputs=PINS,
                   patch=PATCH, lcd_reference=LCD_B, dtb=digest(dtb), pair=hashes)
    (dest / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
