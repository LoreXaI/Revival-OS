"""Public SIM-06 and synthetic finite differences. No private bench."""
import unittest
import contrast


class TestContrasts(unittest.TestCase):
    def test_slopes(self):
        rows = [dict(arm=arm, run=str(i), gets=g, mib=m, minor=17*m+9*g, nfs_mib=480)
                for arm in ("software", "afalg")
                for i, (g, m) in enumerate(((1, 16), (1, 48), (3, 12), (3, 48), (12, 48)))]
        result = contrast.slopes(rows)
        self.assertEqual(len(result), 10)
        self.assertTrue(all(x["slope"] == (17 if x["per"] == "mib" else 9) for x in result))
        self.assertEqual(len(contrast.slopes(rows[:-1])), 8)
        with self.assertRaises(ValueError):
            contrast.slopes(rows + [rows[0]])

    def test_pilot(self):
        series = contrast.contrast("b1-pilot-01")["windows"]
        self.assertEqual([r["minor"] for r in series], [3207, 11939, 0, 0])
        self.assertEqual([r["minor_per_get"] for r in series[2:]], [None, None])

    def test_probe(self):
        pairs = contrast.contrast("b1-probe-01")["pairs"]
        self.assertEqual([p["thread_by_stage"]["inside_contiguous"] for p in pairs], [0, 60, 60, 0])
        self.assertTrue(all(p["thread_by_stage"]["empty"] == 0 for p in pairs))


if __name__ == "__main__":
    unittest.main()
