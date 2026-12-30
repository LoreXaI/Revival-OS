import json
from pathlib import Path
import unittest

import availability


class Availability(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[2] / "wiki/docs/testing/evidence/asym-01-phy/v6"
        self.data = json.loads((path / "availability.json").read_bytes())

    def test_confirm(self):
        availability.verify(self.data)

    def test_missing_import(self):
        self.data["objects"]["combined_nfsd"]["imports"].pop()
        with self.assertRaises(ValueError):
            availability.verify(self.data)

    def test_new_kernel(self):
        self.data["diag"]["exports"]["rxext_get_folio"] = "vmlinux"
        with self.assertRaises(ValueError):
            availability.verify(self.data)

    def test_wrong_provider(self):
        self.data["tmpfs"]["exports"]["shmem_rx_register"] = "nfsd"
        with self.assertRaises(ValueError):
            availability.verify(self.data)
