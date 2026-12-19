"""Regression cases for the two local SATA controller models."""
import json
import unittest

from storage import (HERE, PCI, SOC, PROFILES, PROFILES_SOC, Controller, profile_run,
                     report, search, witness)


class HostChecks(unittest.TestCase):
    def test_published_results(self):
        actual = json.dumps(report(), indent=2, sort_keys=True) + "\n"
        self.assertEqual(actual, (HERE / "results.json").read_text())

    def test_discriminator(self):
        result = search()
        self.assertEqual((result["one_response_pairs"], result["two_response_pairs"],
                          result["distinct_progress"], result["shortest_responses"]),
                         (5, 60, 12, 2))
        keep, clear = result["preserve"], result["clear"]
        self.assertEqual(keep["trace"][:3], clear["trace"][:3])
        self.assertEqual([e["step"] for e in keep["trace"][:4]],
                         ["response_0", "main", "response_1", "ack"])
        a, b = keep["trace"][3], clear["trace"][3]
        self.assertEqual((a["at_us"], a["count"], a["timer_us"]), (53, 1, 103))
        self.assertEqual((b["at_us"], b["count"], b["timer_us"]), (53, 0, None))
        self.assertEqual((b["main"], b["hc"], b["live"]), ("0x8", "0x2", [1, 1, 0, 0]))
        self.assertEqual(clear["trace"][-1]["live"], [0, 1, 0, 0])
        self.assertEqual((keep["actions"], keep["retired"]), (2, 2))
        self.assertEqual((clear["actions"], clear["retired"]), (1, 1))
        self.assertIsNone(b["wakeup_us"])
        self.assertEqual(clear["status"], "no_progress")

    def test_residual_irq(self):
        for lag in (0, 1, 2, 3, 4, 9):
            c = witness("B", "between", False, lag=lag)
            self.assertEqual(c["retired"], 1 + (lag > 3))
            self.assertEqual(c["trace"][3]["timer_us"], None)
        for profile in PROFILES:
            for arrival in ("none", "before", "after"):
                for preserve in (False, True):
                    c = witness(profile, arrival, preserve)
                    self.assertEqual(c["status"], "success")

    def test_independent_hosts(self):
        r4, empty, active = [profile_run(p) for p in PROFILES_SOC]
        pci = r4["hosts"][0]
        self.assertEqual(pci["controller_id"], PCI)
        self.assertEqual(pci["metrics"]["retired"], 128)
        self.assertEqual(pci["metrics"]["actions"], 64)
        self.assertEqual(r4["order"], [9])
        self.assertEqual(empty["order"], [9])
        self.assertIsNone(r4["hosts"][1]["metrics"])
        self.assertEqual(empty["hosts"][1]["metrics"]["reads"], 0)
        self.assertEqual(active["order"], [21, 9])
        self.assertEqual(active["hosts"][1]["controller_id"], SOC)
        self.assertEqual(active["hosts"][1]["metrics"]["retired"], 128)
        for row in (r4, empty, active):
            self.assertEqual(row["hosts"][0], pci)
            self.assertEqual(row, profile_run(row["profile"], reverse_arrival=True))

    def test_reverse_service_isolation(self):
        # A separate exception handles PCIe before Orion 21 is accepted.
        a, b = Controller("pcie"), Controller("soc")
        for c in (a, b):
            c.issue(0, 0)
            c.post(0, 0)
            c.now = 3
        self.assertTrue(a.route.consume(3) and a.irq() and a.quiet())
        self.assertFalse(b.quiet())
        self.assertTrue(b.route.consume(3) and b.irq() and b.quiet())
        for c in (a,b):
            c.verify()
            self.assertEqual(c.retired, {1})


if __name__ == "__main__":
    unittest.main()
