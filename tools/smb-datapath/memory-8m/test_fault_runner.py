"""Offline B1 tests. Optionally replay through the pinned private harness."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import fault_runner as f


def point(n):
    return f"""point {10+n} 123 777 {4+n} 3 {99+n} 0 0 0 0 0 2
VmRSS 404
MemAvailable 300000
oom_kill 0
end {10+n}.01 123 777"""


class TestFaults(unittest.TestCase):
    def test_plans(self):
        self.assertEqual([x["provider"] for x in f.plan("pilot")], ["software", "afalg", "afalg", "software"])
        self.assertEqual([len(x["get_offsets_s"]) for x in f.plan("shape")], [1, 1, 12, 12, 3, 3])
        self.assertEqual({x["planned_bytes"] for x in f.plan("shape")}, {48*f.MIB})
        self.assertTrue(all(x["get_offsets_s"] == [2, 22, 42] for x in f.plan("historical")))

        self.assertTrue(all(not r["sample_after_get"] for r in f.plan("geometry")))
        self.assertEqual([len(x["get_offsets_s"]) for x in f.plan("geometry")[::2]], [1, 3, 3, 1, 12])
        self.assertNotIn("sample_after_get", f.plan("pilot")[0])

    def test_delta(self):
        a = f.parse_point(point(0), 22, 100, 1, 2)
        b = f.parse_point(point(1), 22, 100, 3, 4)
        self.assertEqual(f.delta(a, b)["minflt"], 1)
        self.assertIsNone(a["status_kib"]["VmHWM"])
        self.assertEqual(a["missing_reason"]["VmHWM"], "unavailable")
        for changed in (dict(start=778), dict(pid=124), dict(user=2), dict(vmstat={"oom_kill": 1}),
                        dict(send_ns=1), dict(clk_tck=99), dict(majflt=-1)):
            with self.assertRaises(ValueError):
                f.delta(a, b | changed)
        for text in (point(0)[:-1], point(0).replace("VmRSS", "Bad"), point(0).replace("777 4", "778 4")):
            with self.assertRaises(ValueError):
                f.parse_point(text, 22, 100, 1, 2)

    def test_trace(self):
        events = {("encrypt", 122960): 408, ("encrypt", 16464): 12}
        f.check_trace(events, "afalg", 4*f.MIB, 12)
        f.check_trace({}, "afalg", 16*f.MIB, 0)
        f.check_trace({}, "software", 48*f.MIB, 1)
        for extra in ({("encrypt", 16464): 11}, {("shape-fallback", 16464): 1},
                      {("missing-driver", 0): 1}, {("encrypt", 122960): 409}):
            with self.assertRaises(ValueError):
                f.check_trace(events | extra, "afalg", 4*f.MIB, 12)
        with self.assertRaises(ValueError):
            f.check_trace({}, "software", 8*f.MIB, 1)

    @unittest.skipUnless(os.getenv("B1_PRIVATE_HARNESS"), "optional local fixture")
    def test_private(self):
        m = f.harness(Path(os.environ["B1_PRIVATE_HARNESS"]))
        m.self_test()
        for row in f.plan("pilot")[::2] + f.plan("shape")[::2] + f.plan("geometry")[::2]:
            with tempfile.TemporaryDirectory() as tmp:
                case = Path(tmp)
                (case / "read-timeline.csv").write_bytes(b"start_ns,end_ns,event,\n")
                ticks = iter(range(50))

                def capture(*unused):
                    n = next(ticks)
                    return f.parse_point(point(n), 22, 100, 100*n*f.SEC+1, 100*n*f.SEC+2)

                def active(folder, row, proc, target, start, deadline):
                    for i in range(len(row["get_offsets_s"])):
                        metrics, *_ = m.validate_get(case / f"get-{i+1:02d}.csv", 2000*f.SEC, 3000*f.SEC)
                        self.assertEqual(metrics["out_of_order_count"], 1)
                    return [], [], []

                def nfs(*unused):
                    return dict(verified=True, delivered_bytes=1)

                def endpoint(*unused):
                    return dict(clk_tck=100, uptime=1, uptime_end=2, array_stat=[0]*3, members=[])

                cache = {"nfs-data": dict(page_bytes=4096)}
                proc = SimpleNamespace(poll=lambda: None)
                with patch.object(f, "worker_point", capture), patch.object(m, "prepare", return_value=cache), \
                     patch.object(m, "read_mount", return_value={}), patch.object(m.d, "nfs", nfs), \
                     patch.object(m.d, "cache", return_value=cache), patch.object(m.d, "identity"), \
                     patch.object(m, "bursts", active), patch.object(m, "wait_until"), \
                     patch.object(m, "validate_get", return_value=({}, [2100*f.SEC, 2300*f.SEC], [2200*f.SEC, 2400*f.SEC])), \
                     patch.object(m.k5, "reduce_read", return_value=dict(out_of_order=[2])), \
                     patch.object(m, "summarize", return_value=dict(delivered_bytes=row["planned_bytes"])), \
                     patch.object(m, "eligible", return_value=True), patch.object(m, "reduce_pair", return_value={}), \
                     patch.object(m.time, "monotonic_ns", return_value=10):
                    result = f.window(m, case, {}, row, endpoint, proc, case / "target")
                reads = (len(row["get_offsets_s"]) or 3) if row.get("sample_after_get", True) else 0
                self.assertEqual(result["worker"]["minor_faults"], reads + 1)
                self.assertEqual(len((case / "segments.jsonl").read_text().splitlines()), reads + 1)


if __name__ == "__main__":
    unittest.main()
