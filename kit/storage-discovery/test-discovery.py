#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the Discovery collector against synthetic Linux procfs and sysfs."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
SCHEMA = json.loads((HERE / "discovery.schema.json").read_text())
VALIDATOR = Draft202012Validator(SCHEMA)


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.sys = self.root / "sys"
        (self.sys / "class/block").mkdir(parents=True)
        self.write(self.root / "proc/sys/kernel/osrelease", "6.12.119-private-kernel")
        self.write(self.root / "etc/os-release", 'ID=debian\nVERSION_ID="13"\n')

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n")

    def block(self, path, name, device_id, attrs=None):
        path = self.sys / "devices" / path
        self.write(path / "dev", device_id)
        self.write(path / "size", "2097152")
        (self.sys / "class/block" / name).symlink_to(path)
        for key, value in (attrs or {}).items():
            self.write(path / key, value)
        return path

    def disk(self, path, name, device_id, attrs=None):
        path = self.block(path, name, device_id, attrs)
        (path / "device").mkdir(exist_ok=True)
        return path

    def ata(self, port, model, firmware, *, malformed=False, numbered_link=False):
        identify = port / "link1/dev1.0/ata_device/dev1.0"
        words = [0] * 256
        for index, value in {
            0: 0x0040,
            76: 0x170E,
            82: 0x746B,
            83: 0x7D61,
            84: 0x4123,
            85: 0x7469,
            87: 0x4123,
            206: 0x3035,
        }.items():
            words[index] = value

        for start, width, text in (
            (10, 20, "SERIAL-FIXTURE-ONLY"),
            (23, 8, firmware),
            (27, 40, model),
        ):
            padded = text.ljust(width).encode("ascii")
            words[start : start + width // 2] = [
                int.from_bytes(padded[i : i + 2], "big") for i in range(0, width, 2)
            ]
        if malformed:
            words.pop()
        lines = [
            " ".join(f"{word:04x}" for word in words[i : i + 8])
            for i in range(0, len(words), 8)
        ]
        self.write(identify / "id", "\n".join(lines))
        (self.sys / "class/ata_device").mkdir()
        (self.sys / "class/ata_device/dev1.0").symlink_to(identify)

        link = port / "link1/ata_link/link1"
        self.write(link / "sata_spd", "3.0 Gbps")
        (self.sys / "class/ata_link").mkdir()
        (self.sys / "class/ata_link/link1").symlink_to(link)
        if numbered_link:
            (port / "link1.0").mkdir()

    def run_discovery(self, *args):
        process = subprocess.run(
            ["sh", str(HERE / "discover.sh"), *args],
            env={**os.environ, "RSQK_TEST_ROOT": str(self.root)},
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.assertEqual(process.stderr, "")
        result = json.loads(process.stdout)
        VALIDATOR.validate(result)
        ids = {device["id"] for device in result["devices"]}
        self.assertEqual(len(ids), len(result["devices"]))
        for device in result["devices"]:
            self.assertTrue(set(device["members"]) <= ids)
            self.assertTrue(device["parent"] is None or device["parent"] in ids)
        return result, process.stdout

    def test_inventory_and_private_input(self):
        ata = self.disk(
            "controller/ata1/host0/target0:0:0/0:0:0:0/block/sda",
            "sda",
            "8:0",
            {"queue/scheduler": "none [mq-deadline] kyber", "queue/rotational": "1"},
        )
        self.ata(self.sys / "devices/controller/ata1", "WDC WD20EARX-00PASB0", "51.0AB51")
        part = self.block(
            str(ata.relative_to(self.sys / "devices") / "sda1"), "sda1", "8:1",
            {"partition": "1"},
        )
        usb = self.disk(
            "controller/usb1/1-1/host1/target1:0:0/1:0:0:0/block/sdb",
            "sdb",
            "8:16",
            {"queue/rotational": "0", "device/model": 'private-quote-"invalid"'},
        )
        self.disk(
            "controller/nvme/nvme0/nvme0n1", "nvme0n1", "259:0",
            {"device/model": "Example NVMe", "device/firmware_rev": "1234"},
        )
        raid = self.block(
            "virtual/block/md127", "md127", "9:127",
            {"md/level": "raid1", "md/degraded": "0"},
        )
        (raid / "slaves").mkdir()
        (raid / "slaves/sda1").symlink_to(part)
        (raid / "slaves/sdb").symlink_to(usb)
        dm = self.block("virtual/block/dm-0", "dm-0", "253:0", {"dm/name": "private-volume"})
        (dm / "slaves").mkdir()
        (dm / "slaves/md127").symlink_to(raid)
        self.block("virtual/block/loop0", "loop0", "7:0", {"loop/backing_file": "/private/file"})
        self.write(
            self.root / "proc/self/mountinfo",
            "10 1 9:127 / /private/path rw shared:3 - ext4 /dev/md127 rw\n"
            "11 1 9:127 / /other/path rw - ext4 /dev/md127 rw\n"
            "12 1 0:7 / /private/home rw - nfs private-host:/vol rw",
        )
        report, output = self.run_discovery()
        for private in (
            "SERIAL-FIXTURE-ONLY", "8:16", "private-quote", "private-kernel",
            "private-volume", "/private", "private-host", "/dev/", "sda", "md127", "WD20EARX",
        ):
            self.assertNotIn(private, output)
        self.assertEqual(report["kernel_version"], "6.12.119")
        self.assertEqual(report["distribution"], "debian")
        devices = report["devices"]
        sata = next(d for d in devices if d["transport"] == "sata")
        self.assertTrue(sata["rotational"])
        self.assertEqual(sata["scheduler"], "mq-deadline")
        self.assertEqual(sata["sata_link_bps"], 3_000_000_000)
        self.assertEqual(sata["ata_identify"]["ncq"], "reported")
        self.assertEqual(sata["ata_identify"]["apm"], "not_reported")
        self.assertEqual(sata["ata_identify"]["write_cache_enabled"], "enabled")
        partition = next(d for d in devices if d["kind"] == "partition")
        self.assertEqual(partition["parent"], sata["id"])
        mirror = next(d for d in devices if d["kind"] == "md")
        self.assertEqual(mirror["filesystems"], ["ext4"])
        flash = next(d for d in devices if d["transport"] == "usb")
        self.assertEqual(set(mirror["members"]), {partition["id"], flash["id"]})
        self.assertEqual(mirror["raid_level"], "raid1")
        self.assertEqual(mirror["raid_degraded"], 0)
        mapped = next(d for d in devices if d["kind"] == "dm")
        self.assertEqual(mapped["members"], [mirror["id"]])
        self.assertTrue(any(d["kind"] == "virtual" for d in devices))
        self.assertTrue(all(d["model"] is None and d["firmware"] is None for d in devices))

        optional, output = self.run_discovery("--include-drive-labels")
        self.assertNotIn("SERIAL-FIXTURE-ONLY", output)
        by_transport = {d["transport"]: d for d in optional["devices"] if d["kind"] == "disk"}
        self.assertEqual(by_transport["sata"]["model"], "WDC WD20EARX-00PASB0")
        self.assertEqual(by_transport["sata"]["firmware"], "51.0AB51")
        self.assertEqual(by_transport["nvme"]["model"], "Example NVMe")
        self.assertEqual(by_transport["nvme"]["firmware"], "1234")
        self.assertIsNone(by_transport["usb"]["model"])

    def test_missing_and_truncated_interfaces(self):
        (self.root / "etc/os-release").unlink()
        ata = self.disk("controller/ata1/host0/target0:0:0/0:0:0:0/block/sda", "sda", "8:0")
        self.ata(self.sys / "devices/controller/ata1", "test", "1", malformed=True)
        self.write(ata / "queue/physical_block_size", "invalid")
        self.write(ata / "queue/read_ahead_kb", "9999999999999999")
        report, _ = self.run_discovery("--include-drive-labels")
        self.assertIsNone(report["distribution"])
        (device,) = report["devices"]
        for field in ("queue_depth", "rotational", "physical_sector_bytes", "ata_identify", "model", "read_ahead_kib"):
            self.assertIsNone(device[field])
        self.assertEqual(device["filesystems"], [])

    def test_ignore_identify_on_ambiguous_link(self):
        self.disk("controller/ata1/host0/target0:0:0/0:0:0:0/block/sda", "sda", "8:0")
        self.ata(self.sys / "devices/controller/ata1", "test", "1", numbered_link=True)
        report, _ = self.run_discovery("--include-drive-labels")
        self.assertIsNone(report["devices"][0]["ata_identify"])
        self.assertIsNone(report["devices"][0]["model"])
        self.assertIsNone(report["devices"][0]["sata_link_bps"])

    def test_empty_sysfs(self):
        report, _ = self.run_discovery()
        self.assertEqual(report["devices"], [])


if __name__ == "__main__":
    Draft202012Validator.check_schema(SCHEMA)
    unittest.main()
