"""Reproduce the isolated DTB-only Kbuild and optional r4/C2 archive checks."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

LAB = Path(__file__).resolve().parents[1]
TOOLS = LAB.parents[3] / "kernel/experiments/sata-mv"
sys.path.insert(0, str(TOOLS))
import check_dt

TARGET = "marvell/kirkwood-ts419-6282.dtb"
CANDIDATE = "bfdb3a05a9585e6c86ff44910e463b6101692dd0ea2384e5542eb89f17f89de2"
CANDIDATE_LCD = "0866aa3eead50c191762dbbb62675cbf906578b20bfe62129b5c210216ba5870"


def check(args, work):
    src, obj = work / "src", work / "obj"
    if work.is_relative_to(args.source):
        raise ValueError("use a temporary directory outside the kernel sources")

    def run(*cmd):
        subprocess.run(cmd, check=True)

    config = args.config.read_text()
    expected = {"CONFIG_ARM_APPENDED_DTB=y", "CONFIG_PCI_MVEBU=m", "CONFIG_SATA_MV=m",
                "CONFIG_MV643XX_ETH=y", "CONFIG_PINCTRL_KIRKWOOD=y", "CONFIG_PHY_MVEBU_SATA=y"}
    check_dt.require(expected <= set(config.splitlines()), "unexpected r4 configuration")
    python = [sys.executable, "-B"]
    dtc = [*python, TOOLS / "check_dt.py", args.source, args.config]
    if args.copies:
        run(*python, LAB / "sim/compat.py", args.copies)
        check_dt.require(args.config.read_bytes() ==
                         (args.copies / "images/c2-c0-base/.config").read_bytes(),
                         "Kbuild and archived C2 configuration differ")
        dtc.extend(["--zimage", args.copies / "images/c2-c0-base/zImage",
                    "--reference", args.copies / "pair-c2-c0-base/revival-direct.uImage"])
    run(*dtc)
    shutil.copytree(args.source, src, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    obj.mkdir()
    shutil.copyfile(args.config, obj / ".config")
    board = src / check_dt.BOARD
    if board.resolve() != board:
        raise ValueError("expected local board DTS")
    original = board.read_bytes()
    patch = ("patch", "-p1", "--batch", "--fuzz=0", "-i", check_dt.PATCH)
    dtb = obj / "arch/arm/boot/dts" / TARGET

    def build(label, expected):
        dtb.unlink(missing_ok=True)
        run("make", "-j1", "-C", src, f"O={obj}", "ARCH=arm",
            f"CROSS_COMPILE={args.cross}", TARGET)
        blob = dtb.read_bytes()
        digest = sha256(blob).hexdigest()
        print(label, "Kbuild", len(blob), digest, flush=True)
        check_dt.require(digest == expected, label + " Kbuild DTB")
        return blob

    stock = build("r4", check_dt.BASE)
    run(*patch, "--forward", "-d", src)
    candidate = build("SATA-01", CANDIDATE)
    lcd = check_dt.lcd(work, candidate, config)
    check_dt.require(sha256(lcd).hexdigest() == CANDIDATE_LCD, "SATA-01 LCD fixture")
    synthetic = work / "candidate.dtb"
    synthetic.write_bytes(lcd)
    check_dt.inspect(synthetic)
    run(*patch, "-R", "-d", src)
    check_dt.require(board.read_bytes() == original and
                     build("reverse", check_dt.BASE) == stock, "rollback differs")
    print("PASS isolated Kbuild, LCD topology and reverse")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="clean r4 source tree")
    parser.add_argument("--config", type=Path, required=True, help="r4 LCD Lab .config")
    parser.add_argument("--cross", required=True, help="absolute ARM compiler prefix")
    parser.add_argument("--copies", type=Path, help="optional private C2 and r4 archives")
    opts = parser.parse_args()
    opts.source = opts.source.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="sata-k5-") as directory:
        check(opts, Path(directory).resolve())
