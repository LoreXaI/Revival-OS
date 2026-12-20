#!/usr/bin/env python3
"""Compare TS419 pin requests and probe order offline. Never write a boot image."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import shutil
import tempfile

import check_dt as dt

DEBIAN = "07e72f1e7747ee2275c618063377df2f20f9afa00c9ff859bead98254ff1b7fb"
GE1 = set(range(20, 28)) | set(range(30, 34))
PINS = dt.SOC + "pin-controller@10000/"
STOCK = [[5, 21, 23], [4, 20, 22]]
ACTIVITY = [[15], [16]]
B = dt.HERE / "SATA-01B-ts419-6282.patch"


def arbitrate(sata, order):
    """Exclusive claims, atomic per consumer, default states only."""
    pins = {"GE1": GE1, "SATA": set(sum(sata, []))}
    used, ok = set(), []
    for device in order:
        if not pins[device] & used:
            ok.append(device)
            used.update(pins[device])
    return "+".join(ok)


def verify(path, variant, groups):
    def get(node, prop, kind="s"):
        return dt.run("fdtget", "-t", kind, path, node, prop, text=True).split()

    def pins(group):
        return [int(p.removeprefix("mpp")) for p in get(group, "marvell,pins")]

    dt.inspect(path, groups)
    dt.require(set(pins(PINS + "pmx-ge1")) == GE1, "GE1 pins")
    dt.require(get(PINS + "pmx-ge1", "marvell,function") == ["ge1"], "GE1 function")
    dt.require(get(dt.SOC + "mvsdio@90000", "status") == ["disabled"], "SDIO")
    dt.require(get("/mbus@f1000000/nand@12f", "status") == ["disabled"], "NAND")
    dt.require(get(dt.SOC + "spi@10600", "status") == ["okay"] and
               pins(PINS + "pmx-spi") == [0, 1, 2, 3], "NOR SPI")
    dt.require(get(dt.SOC + "sata@80000", "interrupts", "u") == ["21"], "SoC IRQ")
    uart = dt.SOC + "serial@12100"
    dt.require(get(uart, "status") == ["okay"] and
               get(uart, "pinctrl-0", "x") == get(PINS + "pmx-uart1", "phandle", "x")
               and pins(PINS + "pmx-uart1") == [13, 14], "LCD")
    # Reject any change to the set of GPIO consumers on this specific fixture.
    dts = dt.run("dtc", "-q", "-I", "dtb", "-O", "dts", path, text=True)
    uses = re.findall(r"^\s*(?:[\w,-]+-)?gpios?\s*=", dts, re.M)
    dt.require(len(uses) == 2 and "gpio-hog;" not in dts, "GPIO consumers")
    bank = get(dt.SOC + "gpio@10140", "phandle", "u")
    for button, pin in (("copy", 43), ("reset", 37)):
        dt.require(get("/gpio_keys/button-" + button, "gpios", "u") ==
                   bank + [str(pin - 32), "1"], button)
    for i, group in enumerate(groups):
        dt.require(get(group, "marvell,function") == [f"sata{i}"], "SATA function")
    sata = list(map(pins, groups))
    expected = {"stock": STOCK, "Debian": ACTIVITY, "01A": [], "01B": ACTIVITY}
    dt.require(sata == expected[variant], "SATA pins")
    if variant == "01B":
        dt.require([pins(PINS + f"pmx-sata{i}") for i in range(2)] == STOCK,
                   "SoC definitions modified")
    orders = [arbitrate(sata, order) for order in (("GE1", "SATA"), ("SATA", "GE1"))]
    dt.require(orders == (["GE1", "SATA"] if variant == "stock"
                          else ["GE1+SATA", "SATA+GE1"]), "pin ownership")
    return [",".join(map(str, g)) for g in sata or [[], []]] + orders


def footprint(zimage, data):
    # Synthetic MACs. Only serialise in memory, never export a flash image.
    address = 0x04000000
    image = dt.NOR["legacy"](zimage + data, 2, 0, address, b"Revival Kirkwood direct")
    dt.require(dt.NOR["payload"](image, 2, 0) == (zimage + data, address, address),
               "legacy CRC or payload")
    sector = dt.NOR["SECTOR"]
    dt.require(6 * sector < len(image) <= 7 * sector, "seven sectors")
    return len(image), 7 * sector - len(image)


def compare(work, args):
    source = args.source.resolve()
    folder = work / dt.DTS
    folder.mkdir(parents=True)
    files = ("kirkwood.dtsi", "kirkwood-6281.dtsi", "kirkwood-6282.dtsi",
             "kirkwood-ts219.dtsi", "kirkwood-ts419.dtsi",
             "kirkwood-ts419-6281.dts", dt.BOARD.name)
    for name in files:
        shutil.copyfile(source / dt.DTS / name, folder / name)

    def build(soc):
        return dt.compile_dtb(dt.run("cpp", "-nostdinc", "-I",
                              source / "scripts/dtc/include-prefixes", "-undef",
                              "-D__DTS__", "-x", "assembler-with-cpp", "-P",
                              folder / f"kirkwood-ts419-{soc}.dts"))

    dt.require(sha256(args.debian.read_bytes()).hexdigest() == DEBIAN, "Debian patch")
    orig = build(6281), build(6282)
    dt.require(sha256(orig[1]).hexdigest() == dt.BASE, "baseline")
    zimage = args.zimage.read_bytes()
    dt.require(sha256(zimage).hexdigest() == "2f75e1e13ab658aad9e11211d98b3ce45f85730a00e8546495d586c24a38e50f", "expected H3 zImage")
    print("tree", "6281_changed", "sata0", "sata1", "GE1_first", "SATA_first",
          "LCD_bytes", "wrapper_bytes", "margin_B", "LCD_sha256", sep="\t")
    for variant, patch in (("stock", None), ("Debian", args.debian),
                           ("01A", dt.PATCH), ("01B", B)):
        if patch:
            cmd = ["patch", "-p1", "--batch", "--fuzz=0", "-i", patch.resolve()]
            if variant == "Debian":
                cmd.append(dt.DTS / "kirkwood-ts419.dtsi")
            dt.run(*cmd, "--forward", cwd=work)
        changed = build(6281) != orig[0]
        dt.require(changed == (variant == "Debian"), "unexpected 6281 impact")
        data = dt.lcd(work, build(6282), args.config.read_text())
        if variant == "stock":
            dt.require(sha256(data).hexdigest() == dt.LCD, "LCD baseline")
        path = work / "test.dtb"
        path.write_bytes(data)
        groups = [PINS + f"pmx-sata{i}" for i in range(2)]
        if variant == "01A":
            groups = []
        if variant == "01B":
            groups = [PINS + f"pmx-ts419-sata{i}-act" for i in range(2)]
        print(variant, int(changed), *verify(path, variant, groups),
              len(data), *footprint(zimage, data), sha256(data).hexdigest(), sep="\t")
        if variant == "01B":
            for node, status in ((dt.GE1, "disabled"), (dt.SOC + "mvsdio@90000", "okay")):
                path.write_bytes(data)
                dt.run("fdtput", "-t", "s", path, node, "status", status)
                try:
                    verify(path, variant, groups)
                except ValueError as exc:
                    dt.require(str(exc) in (dt.GE1, "SDIO"), "wrong negative control")
                else:
                    raise ValueError(f"unnoticed mutation at {node}")
        if patch:
            dt.run(*cmd, "-R", cwd=work)
            dt.require(all((folder / f).read_bytes() == (source / dt.DTS / f).read_bytes()
                           for f in files) and build(6282) == orig[1], "reversal")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "config", "debian", "zimage"):
        cli.add_argument(name, type=Path)
    with tempfile.TemporaryDirectory() as tmp:
        compare(Path(tmp), cli.parse_args())
