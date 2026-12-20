#!/usr/bin/env python3
"""Compile the two TS419-6282 trees in isolation. Never emit a boot image."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BUILD = REPO / "buildroot/full-system/kernel"
DTS = Path("arch/arm/boot/dts/marvell")
BOARD = DTS / "kirkwood-ts419-6282.dts"
PATCH = HERE / "SATA-01-ts419-6282.patch"
BASE = "efed24ce092603a520508613507ec0363709bd1fceeb000392086e7a745ba799"
LCD = "5149f1f9ebe725505d1b3e8a78b57f7bee2bdf67e4c91aff77fbc414ea5a9b79"
SOC = "/ocp@f1000000/"
GE1 = SOC + "ethernet-controller@76000"
NOR = runpy.run_path(str(REPO / "recovery/nor-lab/simulate.py"))


def require(ok, label):
    if not ok:
        raise ValueError(label)


def run(*cmd, **opts):
    return subprocess.check_output(cmd, **opts)


def compile_dtb(text):
    return run("dtc", "-q", "-I", "dts", "-O", "dtb", "-", input=text)


def lcd(work, dtb, config):
    work = work / sha256(dtb).hexdigest()
    work.mkdir()
    base, stage, uart = (work / f"{n}.dtb" for n in ("base", "stage", "uart"))
    inventory = work / "synthetic.ini"
    inventory.write_text("[eth0]\naddress=02:00:00:00:00:01\nPHYAD: 0\n"
                         "[eth1]\naddress=02:00:00:00:00:02\nPHYAD: 1\n")
    base.write_bytes(dtb)
    run(sys.executable, "-B", BUILD / "prepare-stage-dtb.py", "--inventory", inventory,
        "--base", base, "--output", stage, "--fdtget", shutil.which("fdtget"),
        "--fdtput", shutil.which("fdtput"))
    dtc = Path(shutil.which("dtc"))
    run(sys.executable, "-B", REPO / "buildroot/thermal-autonomy/prepare-uart1-dtb.py",
        stage, uart, "--dtc", dtc)
    transform = runpy.run_path(str(BUILD / "pack-hardware-checkpoint.py"))["lcd_dtb"]
    return transform(uart.read_bytes(), dtc, config)


def inspect(path, groups=()):
    def get(node, prop, kind="s"):
        return run("fdtget", "-t", kind, path, node, prop, text=True).split()

    def handle(node):
        return get(node, "phandle", "x")[0]

    sata = SOC + "sata@80000"
    pcie = "/mbus@f1000000/pcie@82000000"
    ge = [SOC + "ethernet-controller@72000", GE1]
    phys = [SOC + f"sata-phy@{addr}" for addr in ("82000", "84000")]
    for node in [*ge, *phys, sata, pcie, pcie + "/pcie@1,0", pcie + "/pcie@2,0"]:
        require(get(node, "status") == ["okay"], node)
    for i, node in enumerate(ge):
        port = node + f"/ethernet{i}-port@0"
        phy = SOC + "mdio-bus@72004/ethernet-phy@" + ("X", "1")[i]
        require(get(port, "phy-handle", "x") == [handle(phy)] and
                get(phy, "reg", "u") == [str(i)], port)
        require(get(port, "local-mac-address", "bx") ==
                ["2", "0", "0", "0", "0", str(i+1)], "synthetic MAC")
    mux = SOC + "pin-controller@10000/pmx-ge1"
    require(get(GE1, "pinctrl-0", "x") == [handle(mux)], "GE1 pinctrl")
    require({f"mpp{x}" for x in range(20, 24)} <= set(get(mux, "marvell,pins")), mux)
    require(get(sata, "phys", "x") == list(map(handle, phys)) and
            get(sata, "nr-ports", "u") == ["2"], "SATA PHYs")
    props = run("fdtget", "-p", path, sata, text=True).split()
    if groups:
        require(get(sata, "pinctrl-names") == ["default"], "SATA state")
        require(get(sata, "pinctrl-0", "x") == list(map(handle, groups)), "SATA groups")
    else:
        require(not any(p.startswith("pinctrl-") for p in props), "SATA pinctrl")
    flash = SOC + "spi@10600/m25p128@0"
    partitions = []
    for name in run("fdtget", "-l", path, flash, text=True).split():
        part = flash + "/" + name
        require("read-only" in run("fdtget", "-p", path, part, text=True).split(), part)
        partitions.append((" ".join(get(part, "label")), *map(int, get(part, "reg", "u"))))
    require(sorted(partitions) == sorted(NOR["STOCK"]), "NOR layout")


def check(work, args):
    def preprocess():
        return run("cpp", "-nostdinc", "-I", args.source / "scripts/dtc/include-prefixes",
                   "-undef", "-D__DTS__", "-x", "assembler-with-cpp", "-P", work / BOARD)

    (work / DTS).mkdir(parents=True)
    for name in (BOARD.name, "kirkwood.dtsi", "kirkwood-6282.dtsi",
                 "kirkwood-ts219.dtsi", "kirkwood-ts419.dtsi"):
        shutil.copyfile(args.source / DTS / name, work / DTS / name)
    text = preprocess()
    stock = compile_dtb(text)
    require(sha256(stock).hexdigest() == BASE, "expected r4 read-only base DTB")
    config = args.config.read_text()
    original = lcd(work, stock, config)
    require(sha256(original).hexdigest() == LCD, "expected synthetic LCD fixture")

    if args.reference:
        require(args.reference.is_file() and args.reference.stat().st_size <= 7 * NOR["SECTOR"],
                "expected an unpadded reference uImage")
        body, load, entry = NOR["payload"](args.reference.read_bytes(), 2, 0)
        require(load == entry == 0x04000000, "reference load address")
        private = work / "reference.dtb"
        private.write_bytes(body[-len(original):])
        for i, ge in enumerate((SOC + "ethernet-controller@72000", GE1)):
            run("fdtput", "-t", "bx", private, ge + f"/ethernet{i}-port@0",
                "local-mac-address", "2", "0", "0", "0", "0", str(i+1))
        require(private.read_bytes() == original, "reference DTB differs beyond MACs")
        print("PASS reference DTB after replacing the two MAC addresses")

    # Independent reference: remove only the inherited pair before dtc numbers phandles.
    pair = rb'pinctrl-0 = <&pmx_sata0 &pmx_sata1>;\s+pinctrl-names = "default";'
    require(len(re.findall(pair, text)) == 1, "unexpected SATA inheritance")
    expected = compile_dtb(re.sub(pair, b"", text))
    patch = ["patch", "-p1", "--batch", "--fuzz=0", "-i", PATCH]
    run(*patch, "--forward", cwd=work)
    candidate = compile_dtb(preprocess())
    require(candidate == expected, "changes outside the SATA pinctrl pair")
    result = lcd(work, candidate, config)
    path = work / "test.dtb"
    path.write_bytes(result)
    inspect(path)
    run("fdtput", "-t", "s", path, GE1, "status", "disabled")
    try:
        inspect(path)
    except ValueError as exc:
        require(str(exc) == GE1, "wrong negative control")
    else:
        raise ValueError("disabled GE1 escaped validation")
    run(*patch, "-R", cwd=work)
    require((work / BOARD).read_bytes() == (args.source / BOARD).read_bytes() and
            compile_dtb(preprocess()) == stock, "reverse patch")
    for name, blob in (("r4", stock), ("SATA-01", candidate),
                       ("r4-LCD", original), ("SATA-01-LCD", result)):
        print(name, len(blob), sha256(blob).hexdigest(), sep="\t")
    if args.zimage:
        block = NOR["SECTOR"]
        require(args.zimage.is_file() and 0 < args.zimage.stat().st_size < 7 * block,
                "expected a regular zImage within the kit budget")
        wrapper = NOR["legacy"](args.zimage.read_bytes() + result, 2, 0,
                                0x04000000, b"Revival Kirkwood direct")
        require(6 * block < len(wrapper) <= 7 * block, "seven-block footprint")
        print("synthetic wrapper", len(wrapper), "bytes, margin", 7 * block - len(wrapper))
    print("PASS diff, LCD, GE0/GE1, PCIe, SATA PHYs, NOR layout/RO, negative GE1, reverse")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--zimage", type=Path)
    parser.add_argument("--reference", type=Path, help="optional original r4 uImage, private")
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp), parser.parse_args())
