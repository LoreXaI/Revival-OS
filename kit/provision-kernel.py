#!/usr/bin/env python3
"""Assemble the TS-419P+ LCD Net boot image from verified generic kernel inputs."""

import argparse
from hashlib import file_digest
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "buildroot/full-system/kernel"
THERMAL = ROOT / "buildroot/thermal-autonomy"


def provision(args):
    if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
        raise ValueError("choose a new output directory with an existing parent")
    inputs = args.inputs.resolve(strict=True)
    if args.output.resolve().is_relative_to(inputs) or any(entry.is_symlink() for entry in inputs.rglob("*")):
        raise ValueError("use the extracted regular kernel inputs and a separate output directory")
    tools = {name: shutil.which(name) for name in ("dtc", "fdtget", "fdtput")}
    if not all(tools.values()):
        raise ValueError("install the device-tree-compiler host tools")
    with TemporaryDirectory(prefix=".revival-kernel-", dir=args.output.parent) as temp:
        work = Path(temp)
        kernel = work / "kernel"
        shutil.copytree(inputs, kernel)
        artifacts = kernel / "artifacts"
        checks = runpy.run_path(str(ROOT / "architecture/phase4/audit_firstboot.py"))
        if checks["verified_files"](artifacts) != {"base.dtb", "linux.config", "zImage"}:
            raise ValueError("unexpected kernel input manifest")
        stage, uart = work / "stage.dtb", work / "uart1.dtb"
        subprocess.run([sys.executable, BUILD / "prepare-stage-dtb.py", "--base", artifacts / "base.dtb",
                        "--inventory", args.inventory, "--fdtget", tools["fdtget"],
                        "--fdtput", tools["fdtput"], "--output", stage], check=True)
        subprocess.run([sys.executable, THERMAL / "prepare-uart1-dtb.py", stage, uart,
                        "--dtc", tools["dtc"]], check=True)
        profiles = runpy.run_path(str(BUILD / "pack-hardware-checkpoint.py"))
        dtb = profiles["lcd_dtb"](uart.read_bytes(), tools["dtc"], (artifacts / "linux.config").read_text())
        (artifacts / "kirkwood.dtb").write_bytes(dtb)
        wrap = runpy.run_path(str(ROOT / "recovery/nor-lab/simulate.py"))["legacy"]
        image = wrap((artifacts / "zImage").read_bytes() + dtb, 2, 0, 0x04000000, b"Revival Kirkwood direct")
        if not 6 * 0x40000 < len(image) <= 7 * 0x40000:
            raise ValueError("the boot image differs from the seven-block NOR footprint")
        (artifacts / "revival-direct.uImage").write_bytes(image)
        with (artifacts / "SHA256SUMS").open("w") as record:
            for name in ("kirkwood.dtb", "linux.config", "revival-direct.uImage", "zImage"):
                with (artifacts / name).open("rb") as stream:
                    record.write(f"{file_digest(stream, 'sha256').hexdigest()}  {name}\n")
        kernel.rename(args.output)
    print("Device kernel prepared. Verify the matched kernel and RootFS1 with pack-rescue.py.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "inventory", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        provision(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Kernel assembly failed: {error}\n")


if __name__ == "__main__":
    main()
