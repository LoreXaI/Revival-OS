import json
import unittest
from . import parity, stock, replay


class Closure(unittest.TestCase):
    def test_completion_interval(self):
        r = parity.segment([0, 3, 10, 12, 14], 3, 12)
        self.assertEqual((r["n"], r["inside"], r["p95"]), (2, 2, 7))
        r = parity.segment([0, 3, 10, 12, 14], 4, 10)
        self.assertEqual((r["n"], r["inside"], r["p95"]), (1, 0, 7))
        self.assertIsNone(parity.segment([0, 20], 1, 19)["p95"])

    def test_coverage(self):
        with self.assertRaises(ValueError):
            parity.segment([0, 10], 0, 11)
        with self.assertRaises(ValueError):
            parity.report([])

    def test_limits(self):
        r = dict(id="c", xor_wall_ns=100000000, p95_gap_H_ns=500000,
                 reader_bytes_H=20*131072, spans={"horizon": {"n": 20}, "during": {"inside": 1}},
                 majflt=0)
        q = dict(r, id="q", waves_both=1, both_pending_ns=5000, p95_gap_H_ns=1500000,
                 reader_bytes_H=21*131072, xor_wall_ns=110000000)
        p = parity.compare(q, r)
        self.assertEqual((p["issues"], p["gain_pct"]), ([], 5.0))
        q.update(waves_both=0, p95_gap_H_ns=1500001, xor_wall_ns=110000001)
        self.assertEqual(parity.compare(q, r)["issues"], ["pending-depth", "parity-duration", "p95"])

    def test_control(self):
        rows = json.loads((replay.DATA / "aa.json").read_bytes())
        spec = json.loads((replay.DATA / "protocol-v1.json").read_bytes())["AA"]
        data = stock.report(rows, spec)
        self.assertEqual(data["retransmitted"], 8)
        self.assertEqual(len(data["noisy"]), 6)
        self.assertEqual(sum(r["segments"] for r in data["tcp"]), 178)
        self.assertEqual(data["metrics"]["busy_ns"]["paired"][4], 1550000000)
        rows[0], rows[1] = rows[1], rows[0]
        with self.assertRaises(ValueError):
            stock.report(rows, spec)

    def test_dashboard_and_geometry(self):
        row = json.loads((replay.DATA / "aa.json").read_bytes())[0]
        for k in ("dashboard_ns", "frames", "sink"):
            with self.assertRaises(ValueError):
                stock.rate(dict(row, **{k: []}))

    def test_overlap(self):
        from . import accounting
        self.assertEqual(accounting.union_ns(accounting.clipped([(-1, 5), (1, 2), (3, 10)], 8)), 8)
        pair = accounting.report(*(json.loads((replay.DATA / name).read_bytes())
                                   for name in ("aa.json", "exposure.json")))["second_minus_first"][4]
        self.assertEqual((pair["worker"], pair["other_busy_est"], pair["other_system_est"]), (3, 152, 134))

    def test_end_to_end(self):
        _, matrix, _ = replay.check()
        self.assertEqual([x["passed"] for x in matrix["groups"]], [True, False, True, False])
        self.assertEqual([x["gain_B"]//131072 for x in matrix["groups"][1]["pairs"]], [2, 50, -15])

    def test_corruptions(self):
        import gzip
        rows = json.loads(gzip.decompress((replay.DATA / "reader.json.gz").read_bytes()))
        for k, v in (("completed", 0), ("maps", 0), ("seq", 0), ("depth", 1), ("held", True)):
            bad = dict(rows[2], xor=dict(rows[2]["xor"], **{k:v}))
            with self.assertRaises(ValueError):
                parity.measure(bad, 2)
        rows[0]["reader"]["gaps_ns"][1] = -1
        with self.assertRaises(ValueError):
            parity.measure(rows[0], 0)

    def test_flows(self):
        from .transport import normalise
        a = dict(session_id="test", run_id="a", window_id="w", protocol="smb", flow_id="one",
                 first_ns=1, last_ns=10, continuous=True,
                 before=dict(total_retrans=2, bytes_acked=10, bytes_retrans=2),
                 after=dict(total_retrans=3, bytes_acked=110, bytes_retrans=12),
                 delta=dict(total_retrans=1, bytes_acked=100, bytes_retrans=10))
        b = dict(a, protocol="nfs", flow_id="two")
        self.assertEqual(normalise([a,b])["smb"]["total_retrans"], 1)
        for bad in ([a,b,a], [a,dict(b, continuous=False)], [a,dict(b, after=a["before"])]):
            with self.assertRaises(ValueError):
                normalise(bad)

    def test_single_depth_descriptive(self):
        data = parity.first_depth(json.loads((replay.DATA / "measured.json").read_bytes()))
        self.assertFalse(data["decision_eligible"])
        low, high = data["groups"]
        self.assertEqual(round(low["median_pct"], 2), 37.75)
        self.assertEqual(round(high["median_pct"], 2), 41.97)
        self.assertTrue(all(x["p95_delta_ns"] > 1000000 for x in low["pairs"]))
