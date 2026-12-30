"""TS-419P+ 6282 checks from e6555469 check_dt and compare_855017, scoped to 01B."""

import re
import runpy
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BUILD = REPO / "buildroot/full-system/kernel"
DTS = Path("arch/arm/boot/dts/marvell")
BOARD = DTS / "kirkwood-ts419-6282.dts"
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
    inventory.write_text(
        "[eth0]\naddress=02:00:00:00:00:01\nPHYAD: 0\n[eth1]\naddress=02:00:00:00:00:02\nPHYAD: 1\n"
    )
    base.write_bytes(dtb)
    run(
        sys.executable,
        "-B",
        BUILD / "prepare-stage-dtb.py",
        "--inventory",
        inventory,
        "--base",
        base,
        "--output",
        stage,
        "--fdtget",
        shutil.which("fdtget"),
        "--fdtput",
        shutil.which("fdtput"),
    )
    dtc = Path(shutil.which("dtc"))
    run(
        sys.executable,
        "-B",
        REPO / "buildroot/thermal-autonomy/prepare-uart1-dtb.py",
        stage,
        uart,
        "--dtc",
        dtc,
    )
    transform = runpy.run_path(str(BUILD / "pack-hardware-checkpoint.py"))["lcd_dtb"]
    return transform(uart.read_bytes(), dtc, config)


def inspect(path, groups):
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
        require(
            get(port, "phy-handle", "x") == [handle(phy)] and get(phy, "reg", "u") == [str(i)], port
        )
        require(
            get(port, "local-mac-address", "bx") == ["2", "0", "0", "0", "0", str(i + 1)],
            "synthetic MAC",
        )
    mux = SOC + "pin-controller@10000/pmx-ge1"
    require(get(GE1, "pinctrl-0", "x") == [handle(mux)], "GE1 pinctrl")
    require({f"mpp{x}" for x in range(20, 24)} <= set(get(mux, "marvell,pins")), mux)
    require(
        get(sata, "phys", "x") == list(map(handle, phys)) and get(sata, "nr-ports", "u") == ["2"],
        "SATA PHYs",
    )
    require(get(sata, "pinctrl-names") == ["default"], "SATA state")
    require(get(sata, "pinctrl-0", "x") == list(map(handle, groups)), "SATA groups")
    flash = SOC + "spi@10600/m25p128@0"
    partitions = []
    for name in run("fdtget", "-l", path, flash, text=True).split():
        part = flash + "/" + name
        require("read-only" in run("fdtget", "-p", path, part, text=True).split(), part)
        partitions.append((" ".join(get(part, "label")), *map(int, get(part, "reg", "u"))))
    require(sorted(partitions) == sorted(NOR["STOCK"]), "NOR layout")


GE1_PINS = set(range(20, 28)) | set(range(30, 34))
PINS = SOC + "pin-controller@10000/"
STOCK = [[5, 21, 23], [4, 20, 22]]
ACTIVITY = [[15], [16]]


def arbitrate(sata, order):
    """Exclusive claims, atomic per consumer, default states only."""
    pins = {"GE1": GE1_PINS, "SATA": {pin for group in sata for pin in group}}
    used, ok = set(), []
    for device in order:
        if not pins[device] & used:
            ok.append(device)
            used.update(pins[device])
    return "+".join(ok)


def verify(path):
    groups = [PINS + f"pmx-ts419-sata{i}-act" for i in range(2)]

    def get(node, prop, kind="s"):
        return run("fdtget", "-t", kind, path, node, prop, text=True).split()

    def pins(group):
        return [int(p.removeprefix("mpp")) for p in get(group, "marvell,pins")]

    inspect(path, groups)
    require(set(pins(PINS + "pmx-ge1")) == GE1_PINS, "GE1 pins")
    require(get(PINS + "pmx-ge1", "marvell,function") == ["ge1"], "GE1 function")
    require(get(SOC + "mvsdio@90000", "status") == ["disabled"], "SDIO")
    require(get("/mbus@f1000000/nand@12f", "status") == ["disabled"], "NAND")
    require(
        get(SOC + "spi@10600", "status") == ["okay"] and pins(PINS + "pmx-spi") == [0, 1, 2, 3],
        "NOR SPI",
    )
    require(get(SOC + "sata@80000", "interrupts", "u") == ["21"], "SoC IRQ")
    uart = SOC + "serial@12100"
    require(
        get(uart, "status") == ["okay"]
        and get(uart, "pinctrl-0", "x") == get(PINS + "pmx-uart1", "phandle", "x")
        and pins(PINS + "pmx-uart1") == [13, 14],
        "LCD",
    )
    # Reject any change to the set of GPIO consumers on this specific fixture.
    dts = run("dtc", "-q", "-I", "dtb", "-O", "dts", path, text=True)
    uses = re.findall(r"^\s*(?:[\w,-]+-)?gpios?\s*=", dts, re.MULTILINE)
    require(len(uses) == 2 and "gpio-hog;" not in dts, "GPIO consumers")
    bank = get(SOC + "gpio@10140", "phandle", "u")
    for button, pin in (("copy", 43), ("reset", 37)):
        require(
            get("/gpio_keys/button-" + button, "gpios", "u") == bank + [str(pin - 32), "1"], button
        )
    for i, group in enumerate(groups):
        require(get(group, "marvell,function") == [f"sata{i}"], "SATA function")
    sata = list(map(pins, groups))
    require(sata == ACTIVITY, "SATA pins")
    require([pins(PINS + f"pmx-sata{i}") for i in range(2)] == STOCK, "SoC definitions modified")
    orders = [arbitrate(sata, order) for order in (("GE1", "SATA"), ("SATA", "GE1"))]
    require(orders == ["GE1+SATA", "SATA+GE1"], "pin ownership")
