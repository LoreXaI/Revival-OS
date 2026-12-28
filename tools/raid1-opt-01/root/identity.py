#!/usr/bin/env python3
"""Offline check of the captured module identity on a new boot, not a load gate."""
import argparse
import json
from pathlib import Path
import re
from p1 import P1, KO, REL, require
from diag_image import TARGET, DIAG

NOTES = {
    "REF": "adc0974d95db17f59903122c0f5aed2d2328762b9f1d8af08cfe4dbe2bd6fb82",
    "C4": "44063455cf0826169b2ba78b04a93de934db341f0cbb5c07aed2d02ce0a2dd7c",
    "LDMIA": "a004b288526740b05d8a5356d7f2561b0d8f85a412f7156ccb34ddc7636bd3bc",
    "DIAG-REF": "f8b7c60f191613da81d3990f4cb5e10302f0e95de5fc7780124c2fa2fa2c6067"
}


def expected(tag):
    return dict(release=REL, initstate="live", registered=True, root_ro=True,
                kernel_notes="ae6beb31593c8e28ee77e7e9f441b43fd9e8e940843311ce8b42c92577f722be",
                modules_dep="c7fbee1d60ef5740d316d4f10321fc4ef15a6dd1acfd7594d864799b74ff53b1",
                md_mod_note="e2596268d2cb9911c125c72182c0b9fe8adc410ea15e6b3b598b8712a3b33fc7",
                p1=TARGET if tag == "DIAG-REF" else P1[tag],
                raid1_file=DIAG if tag == "DIAG-REF" else KO[tag],
                raid1_note=NOTES[tag])


def verify(tag, receipt):
    for key in ("previous_boot", "current_boot"):
        require(isinstance(receipt.get(key), str) and re.fullmatch("[0-9a-f]{64}",receipt[key]), key)
    require(receipt["previous_boot"] != receipt["current_boot"], "same boot")
    for k,v in expected(tag).items():
        require(type(receipt.get(k)) is type(v) and receipt[k] == v, k)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tag", choices=NOTES)
    cli.add_argument("receipt", type=Path)
    args = cli.parse_args()
    verify(args.tag, json.loads(args.receipt.read_text()))
    print("Identity consistent. Check signatures, boot chain, array, guards and services separately.")
