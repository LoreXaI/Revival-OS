# SPDX-License-Identifier: GPL-3.0-or-later
import copy
from pathlib import Path
import tempfile
import unittest
import exchange as e


class Evidence(unittest.TestCase):
    def test_p0(self):
        rows = e.validate(e.HERE/"sim06"/e.DIAG)
        self.assertEqual([x["cesa_ops"] for x in rows], [0,137,0,0,0])
        self.assertEqual([x["fallback_ops"] for x in rows], [0,0,128,2,0])
        self.assertTrue(all(x["response_production_ns"] is None for x in rows))

    def test_direction(self):
        data = e.read(e.DATA/"p0-provider.json")
        data["rows"][3]["wire"]["client_message_bytes_histogram"]["8388688"] = 1
        with self.assertRaises(ValueError):
            e.diag_rows(data)

    def test_bad_trace(self):
        data = e.read(e.DATA/"p0-provider.json")
        data["rows"][1]["proof"]["events"].pop()
        with self.assertRaises(ValueError):
            e.diag_rows(data)

    def test_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"diag"
            e.publish(out, e.DIAG, *e.diagnostic())
            with (out/"tcp.jsonl").open("ab") as f:
                f.write(b"{}\n")
            with self.assertRaises(ValueError):
                e.validate(out)

    def test_pairing(self):
        a = dict(cpu_ticks=[1]*8, clk_tck=100, uptime_ns=0, uptime_end_ns=1000,
                 eth_send_ns=0, eth_reply_ns=1, eth_uptime_ns=500,
                 irq={"eth":1, "storage":1, "cesa":1}, ethernet=dict.fromkeys(e.PORT.split(),0))
        b = copy.deepcopy(a)
        b.update(uptime_ns=1000000000, uptime_end_ns=1000001000, eth_uptime_ns=1000000500)
        b["cpu_ticks"][0] += 101
        self.assertIsNone(e.counters(a,b)["cpu_ns"])
        b["irq"]["eth"] -= 1
        with self.assertRaises(ValueError):
            e.counters(a,b)


    def test_worker(self):
        points = [dict(user=i, system=i, minflt=i, majflt=0, clk_tck=100, send_ns=10*i, reply_ns=10*i+1,
                       uptime_ns=i*10, uptime_end_ns=i*10+1) for i in range(2)]
        cache = {"nfs":{"page_bytes":4096}}
        row = dict(cache_before=cache, cache_after=cache, worker=dict(page_bytes=4096, points=points, worker_continuous=True, minor=1, major=0),
                   worker_cpu_ns=20000000, gets=[], start_ns=2, useful_ns=6, first_read_ns=None, smb_bytes=0)
        e.audit_worker(row)
        row["worker_cpu_ns"] = 0
        with self.assertRaises(ValueError):
            e.audit_worker(row)

    def test_gaps(self):
        self.assertEqual(e.progress_stats([[2,1],[4,2]], 9)["smb_max_pause_ns"], 5)
        self.assertEqual(e.progress_stats([[4,1],[5,2]], 6)["smb_max_pause_ns"], 4)
        with self.assertRaises(ValueError):
            e.progress_stats([[5,1],[4,2]], 6)

    def test_altered_aggregate(self):
        for folder in (e.HERE/"sim06").glob("*"):
            if not folder.is_dir() or not e.read(folder/"manifest.json")["timing_eligible"]:
                continue
            rows = e.validate(folder)
            meta = e.read(folder/"manifest.json")
            sockets = [e.decode(x) for x in (folder/"tcp.jsonl").read_bytes().splitlines()]
            for field in ("provider", "smb_max_pause_ns", "counter_busy_ns", "dashboard_p95_ns"):
                changed = copy.deepcopy(rows)
                changed[0][field] = "cesa" if field=="provider" else 999
                with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
                    e.publish(Path(tmp)/"bad", meta["batch_id"], changed, meta["source_sha256"], sockets)

    def test_available_batches(self):
        for folder in (e.HERE/"sim06").glob("*"):
            if folder.is_dir():
                self.assertTrue(e.validate(folder))


if __name__ == "__main__":
    unittest.main()
