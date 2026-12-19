from copy import deepcopy
import unittest

from guard import PROFILES, VECTORS, screen


def fixture(stage, profile, build):
    ref = dict(boot="boot-test", kernel="kernel-test", module="module-test", dtb="stock",
               baseline_dtb="stock", fixture="two-test-drives", mac_build=build,
               controller="11ab:7042", ports=[0, 1, 2, 3], msi=0, ge1_mpp20_23=True,
               test_media_only=True, both_lans=True, thresholds=PROFILES[profile].copy(),
               diag={"S1-on": "on", "S1-off": "off"}.get(stage, "absent"))
    samples = []
    for t in (100, 200, 300):
        row = dict(identity=deepcopy(ref), uptime_cs=t, links_ok=True, ata_ok=True,
                   md_ok=True, thermal_ok=True)
        for i, key in enumerate(VECTORS):
            row[key] = dict(irq=i+30, total=t*(i+1), unhandled=2, last_ms=12)
        samples.append(row)
    return dict(stage=stage, profile=profile, expected=ref, max_gap_cs=150,
                samples=samples, sha256_ok=True)


class Guard(unittest.TestCase):
    def test_allowed(self):
        for build in ("r4-off", "c2-c0-base"):
            for stage in ("S0", "S1-off", "S1-on", "S2"):
                for profile in ("BCDE" if stage == "S2" else "A"):
                    result = screen(fixture(stage, profile, build))
                    self.assertEqual(result["deltas"]["sata"], 200)

    def test_refusals(self):
        for key, value in (("ge1_mpp20_23", False), ("ports", [0, 1]),
                           ("test_media_only", False), ("both_lans", False),
                           ("dtb", "changed"), ("diag", "on"), ("thresholds", [2, 50])):
            doc = fixture("S0", "A", "c2-c0-base")
            doc["expected"][key] = value
            for sample in doc["samples"]:
                sample["identity"][key] = value
            with self.assertRaises(ValueError):
                screen(doc)
        for path, value in ((("identity", "boot"), "reboot"), (("sata", "total"), 0),
                            (("ge1", "irq"), 90), (("sata", "last_ms"), 0),
                            (("ge0", "unhandled"), 1), (("cesa", "total"), -1),
                            (("links_ok",), False), (("uptime_cs",), 500),
                            (("ata_ok",), False), (("md_ok",), False)):
            doc = fixture("S2", "B", "r4-off")
            obj = doc["samples"][1]
            for part in path[:-1]:
                obj = obj[part]
            obj[path[-1]] = value
            with self.assertRaises(ValueError):
                screen(doc)

    def test_corrupt(self):
        doc = fixture("S1-on", "A", "r4-off")
        doc["sha256_ok"] = False
        with self.assertRaises(ValueError):
            screen(doc)


if __name__ == "__main__":
    unittest.main()
