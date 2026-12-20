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

    def test_reordered_reads(self):
        events = [["submit", 1, 1, 0, 100, 0], ["submit", 2, 2, 100, 100, 0],
                  ["recv", 5, 2, 100, 100, 100], ["recv", 15, 1, 0, 100, 100],
                  ["sink", 16, 1, 0, 100, 100], ["sink", 18, 2, 100, 100, 100]]
        stats = e.observer.read_stats(events, 0)
        self.assertEqual(stats["first_read_ns"], 5)
        self.assertEqual(stats["max_read_gap_ns"], 10)
        self.assertEqual(stats["contiguous_bytes"], 200)
        self.assertEqual(stats["out_of_order_count"], 1)
        with self.assertRaises(ValueError):
            e.observer.read_stats(events + [events[3]], 0)

    def test_no_fabricated_stock_metrics(self):
        calls = [dict(message_bytes=8*e.MIB+80, nas_start_ns=100*i, nas_elapsed_ns=99, thread_cpu_ns=50)
                 for i in [1,2]]
        row = dict(calls=calls, status="success", outer_start_ns=1, outer_end_ns=301,
                   integrity=True, provider="nettle", smb_bytes=16*e.MIB, negotiated_read_bytes=8*e.MIB,
                   tx_entry_thread_cpu_ns=100, tx_message_bytes_histogram=e.geometry(8*e.MIB))
        stock = dict(row, tx_profile="stock", explicit_copy_bytes=None, scratch_peak_bytes=None)
        stream = dict(row, tx_profile="stream32", explicit_copy_bytes=0, scratch_peak_bytes=232,
                      internal_limit=32768, batches_per_response=257, encrypt_calls_per_response=259)
        e.verify_copy([stock, stream])
        with self.assertRaises(ValueError):
            e.verify_copy([stock | {"explicit_copy_bytes":0}, stream])

    def test_worker_sampling(self):
        def sample(i, num):
            return dict(begin_ns=2*i, end_ns=2*i+1,
                        children=[dict(ordinal=num, ut=i, st=i, minflt=i, majflt=0, VmRSS=1024)])
        records = [sample(0,1), sample(1,1), sample(2,2), sample(3,1)]
        stats = e.observer.summarize(records)
        self.assertEqual(stats["child_matches"], 1)
        self.assertEqual(stats["child_user_ns"], 10000000)
        self.assertEqual(stats["child_minor_faults"], 1)

    def test_interruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)
            (case/"attempt.json").write_bytes(e.encode(dict(status="interrupted", exception="TimeoutError")))
            (case/"phases.jsonl").write_bytes(e.encode(dict(stage="clients", start=1.2, end=2.3,
                                                         nfs_bytes=8128, nfs={"verified":False})))
            row = e.interrupted(case, {}, 10)
            self.assertEqual(row["planned_windows"], 10)
            self.assertEqual(row["status"], "interrupted")
            self.assertEqual(row["nfs_bytes"], 8128)
            self.assertIsNone(row["integrity"])
            self.assertIsNone(row["worker_cpu_ns"])
            self.assertIsNone(row["smb_bytes"])

    def test_pace(self):
        import pace_reduce as p
        for step in (2,4):
            plan, _ = p.plan(f"pace-{step}s-basic-1pair-01")
            def get(slot, second):
                t = second*p.SEC
                return dict(slot=slot,planned_ns=t,sent_ns=t+1,flushed_ns=t+2,lateness_ns=1,
                            pull_begin_ns=t+3,first_submit_ns=t+4,first_submitted_ns=t+5,first_recv_ns=t+6,
                            first_sink_ns=t+7,last_sink_ns=t+7,pull_end_ns=t+8,verified_ns=t+9,
                            first_read_ns=5, submit_to_recv_ns=2,max_contiguous_gap_ns=6,local_bytes=p.CAP,
                            digest_match=True,sha256=p.DIGEST,read_lengths={str(p.CAP):1})
            gets = [get(i, t) for i,t in enumerate(plan["get_offsets_s"],1)]
            sw = dict(pair_id="1",provider_requested="software",cadence=p.actions(plan,0,gets))
            self.assertEqual(sw["cadence"]["max_interval_ns"],step*p.SEC)
            gets[1].update(first_submit_ns=gets[1]["first_submit_ns"]+1,submit_to_recv_ns=1)
            hw = dict(pair_id="1",provider_requested="afalg",cadence=p.actions(plan,0,gets))
            self.assertEqual(p.differences(hw,sw)["interval_ns"][:2],[1,-1])
            with self.assertRaises(ValueError):
                p.actions(plan,0,gets[:-1])
            gets[0]["read_lengths"] = {str(p.CAP//2):2}
            with self.assertRaises(ValueError):
                p.actions(plan,0,gets)

    def test_anonymous_site_summary(self):
        import site_records as site
        from test_sites import line
        data = site.reduced(site.sites.parse_site(line()+line(2),2))
        site.verify(data,[122960,122960])
        self.assertTrue(all("offsets" not in x for x in data["site_records"]))
        data["site_records"][1]["thread_minflt"] += 1
        with self.assertRaises(ValueError):
            site.verify(data,[122960,122960])

    def test_pace_trace(self):
        import pace_reduce as p
        get = dict(slot=1,planned_ns=1,sent_ns=2,flushed_ns=3,lateness_ns=1,
                   pull_begin_ns=4,first_submit_ns=5,first_submitted_ns=6,first_recv_ns=7,
                   first_sink_ns=8,last_sink_ns=8,pull_end_ns=9,verified_ns=10, decision="submit",
                   max_read_gap_ns=None, first_read_ns=5,submit_to_recv_ns=2,max_contiguous_gap_ns=6,
                   local_bytes=p.CAP,digest_match=True,sha256=p.DIGEST,read_lengths={str(p.CAP):1})
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp)/"trace.csv"
            trace.write_text("start_ns,end_ns,event,seq,offset,length,result,status,file_bytes,max_read,cipher_id\n"
                          + "".join(f"{a},{b},{kind},1,0,122880,122880,0,122880,122880,1\n"
                            for kind,a,b in [("begin",4,4),("submit",5,6),("recv",7,7),("sink",8,8),("end",9,9)]))
            self.assertEqual(p.one_read(get,trace)["first_recv_ns"],7)
            with self.assertRaises(ValueError):
                p.one_read(dict(get,first_recv_ns=8), trace)
            with self.assertRaises(ValueError):
                p.one_read(dict(get,sha256="0"*64), trace)

    def test_cutoff_without_progress(self):
        import pairs
        rows = e.validate(e.HERE/"sim06"/"p0-reference-01")
        r = rows[0]
        r.update(smb_bytes=0,smb_verified_bytes=0,smb_post_cutoff_bytes=0,
                 smb_progress=[], status="timeout", smb_status="protocol_timeout",integrity=None,
                 **e.progress_stats([],r["smb_duration_ns"]))
        r["missing_reason"].update(smb_first_progress_ns="no_progress",integrity="no_local_bytes")
        e.verify_timed(r)
        self.assertIsNone(pairs.metrics(r)["first_progress_s"])
        self.assertEqual(pairs.summary([r])[0]["status"],"timeout")
        self.assertIsNone(e.observer.read_stats([],0)["first_read_ns"])
        self.assertIsNone(e.observer.read_stats([["submit",1,1,0,8,0]],0)["max_read_gap_ns"])

    def test_p2_strict_screen(self):
        import pairs
        rows = e.validate(e.HERE/"sim06"/"p0-reference-01")
        a = dict(rows[0],stage="copies",tx_profile="stock")
        b = dict(a,tx_profile="stream32",smb_bytes=a["smb_bytes"]+8*e.MIB,
                 nfs_bytes=a["nfs_bytes"]-6*e.MIB,dashboard_p95_ns=a["dashboard_p95_ns"]+400_000_000)
        for extra in (0,1):
            b["smb_bytes"] += extra
            b["nfs_bytes"] -= extra
            b["dashboard_p95_ns"] += extra
            pair, = pairs.screen(rows,[b,a])["pairs"]
            self.assertEqual([pair[k] for k in ("smb_gain","nfs_loss","dashboard_increase")], [bool(extra)]*3)
        self.assertEqual(pairs.screen(rows,[a,dict(b,status="interrupted")])["pairs"], [])

    def test_site_tail_before_full(self):
        import site_records as site
        from test_sites import line
        data = site.reduced(site.sites.parse_site(line(1,{3:65616,20:17,21:17,22:17})+line(2),2))
        with self.assertRaises(ValueError):
            site.verify(data,[122960,65616])
        site.verify(data,[122960,65616], ordered=False)
        self.assertEqual(data["site_records"][0]["message_bytes"],65616)
        with self.assertRaises(ValueError):
            site.verify(data,[122960,122960], ordered=False)

    def test_available_batches(self):
        for folder in (e.HERE/"sim06").glob("*"):
            if folder.is_dir():
                self.assertTrue(e.validate(folder))


if __name__ == "__main__":
    unittest.main()
