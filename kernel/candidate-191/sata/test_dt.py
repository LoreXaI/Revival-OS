"""Replay the TS419-6282 LCD profile with synthetic addresses, without H3 media."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import check_dt as dt
from build_dtb import prepare

LCD_CONFIG = """CONFIG_CMDLINE="console=ttynull rdinit=/init initrd=0xa00000,0x900000 panic=0"
CONFIG_NULL_TTY=y
CONFIG_CMDLINE_FORCE=y
"""
SOC = dt.SOC
FAULTS = [
    (dt.GE1, "status", "disabled", dt.GE1),
    (SOC + "ethernet-controller@72000", "status", "disabled", SOC + "ethernet-controller@72000"),
    (SOC + "sata-phy@84000", "status", "disabled", SOC + "sata-phy@84000"),
    (SOC + "mvsdio@90000", "status", "okay", "SDIO"),
    (
        "/mbus@f1000000/pcie@82000000/pcie@2,0",
        "status",
        "disabled",
        "/mbus@f1000000/pcie@82000000/pcie@2,0",
    ),
    (dt.PINS + "pmx-ts419-sata0-act", "marvell,pins", "mpp21", "SATA pins"),
]


def exercise(source):
    with TemporaryDirectory() as work:
        original = prepare(source, Path(work), LCD_CONFIG)
        path = Path(work) / "fault.dtb"
        for node, prop, value, reason in FAULTS:
            path.write_bytes(original)
            dt.run("fdtput", "-t", "s", path, node, prop, value)
            try:
                dt.verify(path)
            except ValueError as exc:
                if str(exc) != reason:
                    raise
            else:
                raise AssertionError((node, prop))
        print("PASS 01B, LCD, NOR, reversal and", len(FAULTS), "injected failures")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    exercise(cli.parse_args().source.resolve())
