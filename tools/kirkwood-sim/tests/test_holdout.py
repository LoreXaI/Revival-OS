import unittest

from adapters.holdout import domain, actual, scores


class ExternalProtocol(unittest.TestCase):
    def setUp(self):
        self.w=dict(session_id="test",replica=1,coverage_ns=60_000_000_000,
                    percentile_method="nearest_rank",status="success",integrity=True,rx_usec=250,tx_usec=0,rx_budget=64,
                    tx_credit=64,refill_credit=64,md_state="idle",read_max_bytes=8388608,
                    negotiated_read_bytes=8388608,read_actual_bytes=8388608,nfs_offer_Bps=8388608,useful_ns=60_000_000_000,
                    counter_start_ns=0,counter_end_ns=63_000_000_000,eth_first_uptime_ns=0,
                    eth_last_uptime_ns=62_000_000_000,irq={"30":620},polls=1240,mac_frames=6200,
                    softirq_ns=3_000_000_000,smb_bytes=60000,nfs_bytes=120000,
                    smb_max_pause_ns=10**9,dashboard_p95_ns=300,dashboard_p99_ns=500,pair_id="p")

    def test_clocks(self):
        metrics=actual(self.w)
        self.assertEqual((metrics["irq_eth_per_s"],metrics["poll_per_s"],metrics["total_frames_per_s"]),
                         (10,20,100))
        self.assertEqual(metrics["smb_Bps"],1000)
        self.assertIsNone(metrics["softirq_fraction"])
        self.w.update(eth_last_uptime_ns=None)
        self.assertIsNone(actual(self.w)["irq_eth_per_s"])

    def test_external_pairs(self):
        other=dict(self.w,negotiated_read_bytes=262144,read_actual_bytes=262144,read_max_bytes=262144,smb_max_pause_ns=2000)
        rows=list(scores([self.w,other]))
        self.assertEqual(len(rows),16)
        pause=next(x for x in rows if x["metric"]=="smb_pause_ns")
        self.assertEqual((pause["complete_pairs"],pause["predicted_ties"],pause["opposite"]),(1,1,0))
        self.assertEqual(pause["delta_256k_minus_8m_min"],2000-10**9)
        self.assertEqual(domain(dict(self.w,integrity=False)),"integrity")
        self.assertEqual(domain(dict(self.w,rx_usec=64)),"configuration")
        self.assertEqual(domain(dict(self.w,nfs_offer_Bps=None,missing_reason={"nfs_offer_Bps":"uncapped"})),"free")

    def test_not_sister_windows(self):
        other=dict(self.w,negotiated_read_bytes=262144,read_actual_bytes=262144,read_max_bytes=262144,session_id="other")
        self.assertTrue(all(not r["complete_pairs"] for r in scores([self.w,other])))
        self.assertEqual(domain(dict(self.w,coverage_ns=0)),"duration")
        self.assertEqual(domain(dict(self.w,negotiated_read_bytes=0)),"negotiation")

    def test_overlap_and_supersession(self):
        from adapters.k5_snapshots import separate, supersession
        w=dict(self.w,run_id="r",window_id="w",start_ns=1,end_ns=65_000_000_000)
        new=dict(w,session_id="s3",start_ns=w["end_ns"],end_ns=130_000_000_000,
                 counter_start_ns=w["counter_end_ns"],counter_end_ns=140_000_000_000,
                 eth_first_uptime_ns=w["eth_last_uptime_ns"],eth_last_uptime_ns=150_000_000_000)
        separate([new],[w])
        supersession([w],[dict(w,initial={})])
        with self.assertRaisesRegex(ValueError,"existing observations"):
            supersession([w],[dict(w,softirq_ns=10)])
        for k in ("start_ns","counter_start_ns","eth_first_uptime_ns"):
            with self.assertRaisesRegex(ValueError,"overlap"):
                separate([{**new,k:new[k]-1}],[w])
        with self.assertRaisesRegex(ValueError,"session"):
            separate([dict(new,session_id=w["session_id"])],[w])

    def test_snapshot_reduction(self):
        from adapters.k5_snapshots import COUNTERS, snapshot
        storage=[dict(scope=s,state="idle",controller_id="pcie_7042",port=None,read_sectors=0)
                 for s in ("md","member0","member1")]
        def endpoint(t):
            return dict(coherent=True,clk_tck=100,uptime_ns=t,uptime_end_ns=t,storage=storage,
                        ethernet=dict(dict.fromkeys(COUNTERS.values(),0),c0_irq_snapshots=0),
                        irq={"30":0,"35":0,"37":0},cpu_ticks=[0]*10)
        before,after=endpoint(0),endpoint(100_000_000)
        markers=[dict(ordinal=i,marker=name,client_ns=t,send_ns=t-1,nas_ns=t)
                 for i,(name,t) in enumerate(zip(("ethernet-endpoint","begin","end","ethernet-endpoint"),
                                                  (2,3,7,9)))]
        w=dict(self.w,**dict.fromkeys(COUNTERS,0),markers=markers,before=before,after=after,
               counter_end_ns=100_000_000,start_ns=3,end_ns=7,eth_first_send_ns=1,
               eth_first_reply_ns=2,eth_first_uptime_ns=2,eth_last_send_ns=8,eth_last_reply_ns=9,
               eth_last_uptime_ns=9,irq=dict(before["irq"]),cpu_ns=0,counter_busy_ns=0,softirq_ns=0,
               storage=storage,smb_verified_bytes=60000,nfs_verified_bytes=120000)
        snapshot(w)
        for key in ("polls","smb_verified_bytes","counter_busy_ns","eth_first_reply_ns"):
            with self.assertRaises(ValueError):
                snapshot({**w,key:123})
        ssh=dict(w,application_protocol="ssh",direction="rx",smb_bytes=None,nfs_bytes=None,
                 planned_rx_bytes=1,application_rx_bytes=1,planned_tx_bytes=0,application_tx_bytes=0)
        snapshot(ssh)
        with self.assertRaisesRegex(ValueError,"SSH"):
            snapshot(dict(ssh,direction="bidir"))
        after["irq"]["35"]=1
        with self.assertRaisesRegex(ValueError,"35"):
            snapshot(w)

    def test_wire_geometry(self):
        from adapters.bench_audit import geometry
        rows=[dict(read_cap_bytes=k*1024,verified_bytes=16777216,transform_overhead_bytes=52,
                   direction="nas-to-client",single_read_geometry_matches=True,
                   message_bytes_histogram=hist,provider_actual=None,provider_missing_reason="unknown")
              for k,hist in ((96,{"98384":170,"65616":1}),(120,{"122960":136,"65616":1}),
                             (128,{"131152":128}))]
        a,b,c=geometry(rows)
        self.assertIsNone(a["modeled_stream96_tail_bytes"])
        self.assertEqual((b["file_tail_bytes"],b["tail_message_bytes"]),(65536,65616))
        self.assertEqual((c["file_tail_bytes"],c["modeled_stream96_tail_bytes"]),(0,32848))
        rows[-1]["message_bytes_histogram"]={"131152":127}
        with self.assertRaisesRegex(ValueError,"histogram"):
            list(geometry(rows))

    def test_external_inventory(self):
        from adapters.bench_audit import counters
        failed=dict(run_id="r",window_id="w",status="precondition_failed",stop_reason="preflight")
        self.assertEqual(counters(failed),failed)
        member=dict(scope="member0",controller_id="pcie_7042",port=None,read_sectors=100,
                    write_sectors=20)
        result=counters({**self.w,**failed,"status":"success","stop_reason":None,
                         "irq":{"30":12,"35":4,"37":3},"initial":{"cold_start":True},
                         "before":{"storage":[member]},
                         "after":{"storage":[dict(member,read_sectors=105,write_sectors=19)]}})
        self.assertEqual(result["storage"][0],dict(member,read_sectors=5,write_sectors=None))
        self.assertEqual((result["eth_ns"],result["nas_ns"]),(62_000_000_000,63_000_000_000))
