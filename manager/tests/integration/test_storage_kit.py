"""Rehearse file transfer using the real offline assembler's own synthetic root."""

import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

import pytest

from revival_manager.storage import simulate


@pytest.mark.skipif(sys.platform != "linux" or sys.version_info < (3, 12) or
                    not all(shutil.which(x) for x in ("sfdisk", "mke2fs", "debugfs", "e2fsck", "blkid")),
                    reason="Needs Linux with the release kit dependencies")
def test_kit_usb_roundtrip(tmp_path):
    kit = Path(__file__).resolve().parents[3] / "kit"
    tools = runpy.run_path(str(kit / "test-assemble-usb.py"))
    root = tools["root_fixture"](tmp_path, "root", tools["STATE_UUID"] + "\n", (tools["KERNEL"],))
    assembly = tmp_path / "usb"
    subprocess.run([sys.executable, kit / "assemble-usb.py", root, assembly], check=True, timeout=90)
    approved = tools["sha"](assembly / "usb.img")
    destination = tmp_path / "rehearsal.img"
    backup = simulate(assembly, destination, approved)
    report = json.loads((assembly / "assembly.json").read_text())
    assert backup.sha256 == report["sha256"]["usb.img"] == tools["sha"](destination)
    assert backup.size == report["layout"]["bytes"]
    with destination.open("rb") as stream:
        for partition, name in (("p1", "root.ext4"), ("p2", "state.ext4")):
            region = report["layout"][partition]
            kit_digest = runpy.run_path(str(tools["PLAN"]))["digest"]
            assert kit_digest(stream, region["offset"], region["bytes"]) == report["sha256"][name]
