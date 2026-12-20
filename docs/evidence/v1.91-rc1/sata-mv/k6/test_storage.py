"""Unit, isolation and replay checks for SATA-06."""
import json
import unittest

from arbiter import Arbiter
from sectors import compare
from sata06 import HERE, PCI, SOC, make_report, scenario


class GrantChecks(unittest.TestCase):
    def test_fifo_and_overlap(self):
        a = Arbiter("low")
        x = a.reserve(7, "disk", 4096, 20000)
        y = a.reserve(7, "mac", 4097, 0)
        self.assertEqual((x.bus_ns, x.memory_ns, x.end_ns), (1024, 128, 21159))
        self.assertEqual((y.queue_ns, y.bus_ns, y.memory_ns, y.end_ns), (1152, 2048, 256, 3463))
        self.assertLess(y.end_ns, x.end_ns)
        self.assertEqual(a.reserve(22000, "disk", 1).queue_ns, 0)

    def test_reject_invalid(self):
        a = Arbiter("low")
        a.reserve(1, "x", 5)
        for args in ((0, "x", 2), (1, "y", -1), (2, "", 3),
                     (2, "x", False), (2.5, "x", 1), (3, "x", 1, -3)):
            with self.assertRaises(ValueError):
                a.reserve(*args)

    def test_no_queue(self):
        for profile in ("off", "none"):
            a = Arbiter(profile)
            for name in ("disk", "mac"):
                r = a.reserve(0, name, 2048, 100)
                self.assertEqual(r.queue_ns, 0)
                self.assertEqual(r.end_ns, 100 if profile == "off" else 1252)


class ResourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = make_report()
        cls.rows = cls.report["simulations"]

    def test_reproduction(self):
        self.assertEqual(len(self.rows), 32)
        self.assertEqual(json.dumps(self.report, indent=2, sort_keys=True) + "\n",
                         (HERE / "results.json").read_text())

    def test_balance(self):
        for r in self.rows:
            self.assertEqual(r["elapsed_ns"], r["cpu_irq_ns"]+r["cpu_deferred_ns"]+r["idle_ns"])
            cost = 1200 * sum(r["snapshots"].values())
            deferred = 0
            for host in r["devices"]:
                disk = host["controller_id"] in (PCI, SOC)
                if host["binding"] == "absent":
                    self.assertIsNone(host["irq_actions"])
                    self.assertFalse(host["ports"])
                    continue
                cost += host["irq_actions"] * (3440 if disk else 1700)
                for port in host["ports"]:
                    self.assertEqual(port["issued"], 64)
                    self.assertEqual(port["completed"], 64)
                    if disk:
                        self.assertLessEqual(port["peak_ncq"], 31)
                    deferred += (1600 if disk else 8000) * 64
            self.assertEqual((cost, deferred), (r["cpu_irq_ns"], r["cpu_deferred_ns"]))

    def test_same_arrivals(self):
        for profile in ("off", "none", "low", "high"):
            for reverse in (True, False):
                a, b = [scenario(t, profile, reverse) for t in ("lan2_7042", "lan2_empty")]
                self.assertEqual(a["devices"][:3], b["devices"][:3])
                self.assertEqual(a["elapsed_ns"], b["elapsed_ns"])
                self.assertEqual(b["devices"][3]["irq_actions"], 0)
                self.assertEqual(a["snapshots"], b["snapshots"])

    def test_shared_snapshot(self):
        for row in self.rows:
            if row["topology"]=="lan2_dual" and row["profile"] in ("off", "none"):
                self.assertEqual(row["snapshots"], {"15,11":64, "21,9":64})
            for host in row["devices"]:
                for port in host["ports"]:
                    if row["profile"] in ("off", "none"):
                        self.assertEqual(port["queue_ns"], 0)


class SectorTests(unittest.TestCase):
    def test_idle_only(self):
        rows = json.loads((HERE / "sectors.json").read_text())["windows"]
        self.assertEqual(len(rows), 31)
        self.assertEqual(sum(r["equal"] is None for r in rows), 1)
        for row in rows:
            if row["equal"] is not None:
                self.assertEqual(row["states"], ["idle", "idle"])
                self.assertEqual(row["md"], row["member0"]+row["member1"])

    def test_extra_reads_are_reported(self):
        def storage(n):
            return [dict(controller_id="pcie_7042", scope=k, read_sectors=n)
                    for k in ("md", "member0", "member1")]
        row = dict(before={"storage": storage(0)}, after={"storage": storage(8)},
                   storage=storage(8))
        self.assertFalse(compare(row)["equal"])


if __name__ == "__main__":
    unittest.main()
