# SPDX-License-Identifier: GPL-3.0-or-later
"""Check consistency with the archived v1 build and v3-TX receipts, without private files."""
from pathlib import Path
import json
import unittest

E = Path(__file__).resolve().parents[4]/"wiki/docs/testing/evidence/diag-v3"


class PublicArchive(unittest.TestCase):
    def setUp(self):
        self.tx = json.loads((E/"v1/package.json").read_bytes())
        self.base = json.loads((E/"v1/variants.json").read_bytes())
        self.ra = json.loads((E/"v2/packra.json").read_bytes())

    def test_origins(self):
        self.assertEqual(self.ra["backup_TX"], self.tx["receipt"])
        self.assertEqual(self.ra["input_manifest"], self.base["kernels"]["TX-RA"]["receipt"])
        self.assertNotEqual(self.tx["receipt"], self.ra["receipt"])
        self.assertEqual(self.ra["profile"], "v3-tx-ra")
        self.assertFalse(self.ra["installed"] or self.ra["signed_for_device"]
                         or self.ra["physical_authorization"])

    def test_image(self):
        artifacts = self.base["kernels"]["TX-RA"]["artifacts"]
        self.assertEqual(self.ra["zImage"], artifacts["obj/arch/arm/boot/zImage"])
        self.assertEqual(self.ra["notes"], artifacts["notes"])
        self.assertEqual(self.ra["image_B"]+self.ra["prefix_free_B"], 7*262144)
        self.assertNotEqual(self.ra["model_prefix_00"], self.ra["forward_prefix_ff"])
        self.assertNotEqual(self.ra["payload"], self.tx["payload_sha256"])
        self.assertEqual(self.ra["forward"], self.ra["files"]["forward/SHA256SUMS"])
        for branch in ("TX", "TX-RA"):
            arm = self.base["kernels"][branch]["artifacts"]
            self.assertEqual(self.ra["ethernet"], arm["obj/drivers/net/ethernet/marvell/mv643xx_eth.o"])

    def test_return(self):
        for k,v in self.base["common"].items():
            self.assertEqual(self.ra[k], v)
        self.assertEqual(self.ra["p1"], self.ra["return_p1"])
        for k,v in self.tx["files"].items():
            if k.startswith("return/") or k.endswith("RootFS1-stock.bin"):
                self.assertEqual(self.ra["files"][k], v)


if __name__ == "__main__":
    unittest.main()
