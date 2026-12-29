from unittest import TestCase

from . import dump, read
from .pcie import PROFILE, ROOT, ENDPOINT, profile96, validate, compare, report


class TestKirkwoodLink(TestCase):
    def test_extract(self):
        p = profile96()
        self.assertEqual(p.decoded_B_s, 250000000)
        self.assertAlmostEqual(p.ceiling(128, 20), 103.10, places=2)
        self.assertAlmostEqual(p.ceiling(128, 24), 100.39, places=2)
        self.assertLess(p.ceiling(128, 28), 98)
        self.assertLess(p.ceiling(64, 20), 91)
        self.assertEqual((PROFILE.parent/"model.json").read_text(), dump(report()))

    def test_inconsistent(self):
        for addr, key, value in [(ENDPOINT, "lanes", 4), (ROOT, "MPS_B", 256),
                                 (ENDPOINT, "devctl", "0x0000"), (ROOT, "lnksta", "0x3012"),
                                 (ENDPOINT, "MRRS_B", 128)]:
            data = read(PROFILE)
            data["ports"][addr][key] = value
            with self.assertRaises(ValueError):
                validate(data)

    def test_payload(self):
        for invalid in (0, 3, 256, 512, 262144):
            with self.assertRaises(ValueError):
                profile96().ceiling(invalid, 20)

    def test_rate_and_cost(self):
        out = compare(12.768, 12.768 * .85, 32)
        self.assertAlmostEqual(out["freed_cpu_points"], 6.12864)
        self.assertAlmostEqual(out["upper_rate_change_pct"], 100 * (.15 / .85))
        blocked = compare(9, 8, 32)
        self.assertEqual(blocked["upper_rate_change_pct"], 0)
        self.assertGreater(blocked["freed_cpu_points"], 0)
        with self.assertRaises(ValueError):
            compare(12.768, 10, 90)
        with self.assertRaises(ValueError):
            compare(0, 8, 32)
