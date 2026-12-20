"""Offline-only checks. No target, credentials or hardware."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

import exchange as x
import matrix as m
import offline as o


def hashes(names):
    return {k:m.sha(m.encode(k)) for k in names}


def points(start,seconds,tx=300):
    def make(i):
        t = start+(seconds+2)*i*o.NS-o.NS
        sec = t//o.NS
        mib = dict.fromkeys(o.MIB_NAMES+o.ERRORS,0)
        mib.update(good_frames_received=250*sec,good_frames_sent=tx*sec,frames_1024_to_max_octets=200*sec)
        return dict(clk_tck=100,cpu_ticks=[sec*k for k in (40,0,0,40,10,5,5,0)],
                    uptime_ns=t,uptime_end_ns=t+10000000,mem_available_kib=10000,
                    irq={"30":50*sec,"35":20*sec,"37":sec},ethernet=mib,eth_uptime_ns=t,
                    eth_irq=50*sec,eth_send_ns=t+20000000,eth_reply_ns=t+30000000,
                    counter_send_ns=t,counter_reply_ns=t+10000000)
    return dict(before=make(0),after=make(1),memavail_min_kib=10000,
                dashboard=[dict(start_ns=start+i*o.NS,latency_ns=10) for i in range(0,seconds,3)])


def closed(directory):
    ref = m.schedule("R1")
    specs = [r for r in ref if r["phase"]=="F2" and r["load"]=="SMB+two-clients+NFS8" and r["step"]==6]
    sid = specs[0]["session_id"]
    sources = hashes(("build","controller","client","cleanup","runner"))
    sources.update(plan=m.sha(m.encode(ref)),guard=m.P["guard"]["ethernet_guard.py"],
                   policy=m.sha((m.HERE/"policy.json").read_bytes()))
    result = dict(source_kind="synthetic",cleanup_verified=True,session_id=sid,selected="R1",
                  batch_id=sid+"-01",acquisition_sha="a"*40,source_sha256=sources,windows=[],tcp=[])
    src = directory/"in"
    src.write_bytes(b"abcdef")
    for index,spec in enumerate(specs):
        ids = {k:spec[k] for k in x.IDS}
        start = (100+index*100)*o.NS
        clients = {}
        for j in (1,2):
            target = directory/f"out{j}"
            target.write_bytes(b"abcdef")
            detail = o.prefix(target,src,[(start+100,1),(start+200,3+j)],start,start+60*o.NS)
            detail.update(status="bench_cutoff",start_ns=start,cutoff_ns=start+60*o.NS)
            clients[f"smb{j}"] = detail
        item = dict(ids, integrity=True,md_state="idle",status="success",loss=[],guard_causes=[],
                    cache_matched=True,start_ns=start,end_ns=start+60*o.NS,
                    useful_ns=60*o.NS,coverage_ns=60*o.NS,clients_detail=clients,
                    nfs_bytes=1,nfs_verified_bytes=1,source_row_sha256=m.sha(m.encode(spec)),
                    negotiated_read_bytes=8*m.MIB,read_max_bytes=8*m.MIB,
                    worker_peak_rss_kib=1000,**points(start,60))
        result["windows"].append(item)
        counts = dict.fromkeys(o.TCP,1)
        for proto,num in (("smb",2),("nfs",1)):
            aliases = {j:f"{proto}{j}" for j in range(1,num+1)}
            before = {j:counts for j in aliases}
            after = {1:dict.fromkeys(o.TCP,3)}
            result["tcp"].extend(dict(f,**ids) for f in o.tcp(before,after,proto,aliases,500,700))
    return result


class Tests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)

    def test_orders(self):
        for selected in ("R0","ETH-H","R1"):
            rows = m.schedule(selected)
            with redirect_stdout(StringIO()):
                m.freeze(self.path/selected,selected)
                with self.assertRaises(FileExistsError):
                    m.freeze(self.path/selected,selected)
            self.assertEqual(len(rows),289 if selected=="R0" else 339)
            self.assertEqual(len(rows),len({tuple(r[k] for k in x.IDS) for r in rows}))
            f1 = [r for r in rows if r["phase"]=="F1"]
            self.assertEqual([r["image"] for r in f1[::18]],["R0","ETH-H","R1","ETH-H","R0"])
            for i in range(1,6):
                step = [r for r in f1 if r["step"]==i]
                self.assertEqual({r["stack"] for r in step},{"S0"})
                self.assertEqual([r["load"] for r in step[::3]],
                                 list(m.DRIVER[::1 if i%2 else -1]))
            for image in {selected,"R0"}:
                for load in m.LOADS:
                    self.assertEqual([r["stack"] for r in rows if r["image"]==image
                                      and r["load"]==load and r["phase"]=="F2"],
                                     ["S"+d for d in "01101001"])
        with self.assertRaises(ValueError):
            m.schedule("R1B")

    def test_common(self):
        base = m.schedule("common")
        self.assertEqual(len(base),284)
        ids = set()
        for selected in ("R0","ETH-H","R1"):
            all_rows = m.schedule(selected)
            self.assertEqual(all_rows[:284],base)
            suffix = {tuple(r[k] for k in x.IDS) for r in all_rows[284:]}
            self.assertFalse(suffix & ids)
            ids |= suffix
        for spec in (r for r in m.schedule("R1") if r["phase"] in ("proof","F3")):
            item = dict({k:spec[k] for k in x.IDS},source_row_sha256="b"*64,
                        integrity=True,status="success",guard_causes=[],md_state=spec["md_expected"])
            with self.assertRaises(ValueError):
                x.record(spec,item)
            item["phase_receipt_sha256"]="c"*64
            self.assertEqual(x.record(spec,item)["review_scope"],"index_only")

    def test_early(self):
        spec = next(r for r in m.schedule("common") if r["phase"]=="F1")
        d = closed(self.path)
        del d["selected"]
        d.update(tcp=[],session_id=spec["session_id"],batch_id=spec["session_id"]+"-01")
        d["source_sha256"]["plan"]=m.sha(m.encode(m.schedule("common")))
        start=10*o.NS
        w = dict({k:spec[k] for k in x.IDS},source_row_sha256="a"*64,integrity=True,
                 status="success",guard_causes=[],md_state="idle",loss=[],cache_matched=True,
                 tx_bytes=0,rx_bytes=64*m.MIB,nfs_bytes=0,nfs_verified_bytes=0,start_ns=start,
                 end_ns=start+32*o.NS,coverage_ns=32*o.NS,useful_ns=32*o.NS,
                 digest_expected="d"*64,digest_observed="d"*64,**points(start,32))
        d["windows"]=[w,dict(w,run_id="r2-1",source_row_sha256="b"*64,status="interrupted",
                            before=None,after=None,stop_reason="heartbeat-expired")]
        files,_=x.build(d)
        self.assertEqual(json.loads(files["manifest.json"])["plan_scope"],"common")
        self.assertEqual(json.loads(files["windows.jsonl"].splitlines()[0])["cpu_ns"],17*o.NS)
        for which in ("plan","single","overrun","missing","cpu","irq","short_cpu","short_eth","ticks"):
            z=deepcopy(d)
            item=z["windows"][0]
            if which=="plan": z["source_sha256"]["plan"]=m.sha(m.encode(m.schedule("R1")))
            if which=="single": item["dashboard"]=item["dashboard"][:1]
            if which=="overrun": item["after"]["ethernet"]["rx_overrun"]=1
            if which=="missing": del item["before"]
            if which=="cpu": item["cpu_ns"]=1
            if which=="irq": item["irq"]={}
            if which=="short_cpu":
                for key in ("uptime_ns","uptime_end_ns"):
                    item["after"][key]=item["before"][key]+3*o.NS
                item["after"]["cpu_ticks"]=[n+3*k for n,k in
                    zip(item["before"]["cpu_ticks"],(40,0,0,40,10,5,5,0))]
            if which=="short_eth": item["after"]["eth_uptime_ns"]=item["before"]["eth_uptime_ns"]+1
            if which=="ticks": item["after"]["cpu_ticks"][3]+=500
            with self.assertRaises(ValueError,msg=which):
                x.build(z)

    def test_limits(self):
        for load in (*m.DRIVER,*m.LOADS):
            rows = [r for r in m.schedule("R0") if r["phase"]=="AA" and r["load"]==load]
            for r in rows:
                r.update(eligible=True,metrics=dict.fromkeys(m.metrics(load),10**8),
                         resolution=dict.fromkeys(m.metrics(load),1))
            self.assertFalse(m.calibrate(load,rows)["suspended"])
            self.assertTrue(m.calibrate(load,rows[:-1])["suspended"])
            rows[0]["resolution"]["dashboard_p95_ns"]=None
            self.assertTrue(m.calibrate(load,rows)["suspended"])
            rows[0]["resolution"]["dashboard_p95_ns"]=1
            rows[0]["metrics"]["dashboard_p95_ns"] += 2*o.NS
            self.assertTrue(m.calibrate(load,rows)["suspended"])
            with self.assertRaises(ValueError):
                m.calibrate(load,rows[::-1])

    def test_guard(self):
        ok = dict(nas_uptime_cs=10,irq=20,unhandled=0,last_unhandled_ms=0)
        irq = ("irq",[ok,dict(ok,nas_uptime_cs=20,irq=21)],0)
        health = ("health",[dict(ok,irq=None)],0)
        self.assertEqual(o.guard_causes(irq,health),[])
        for code,kind in [("heartbeat-expired","telemetry"),("remote-interrupts","telemetry"),
                          ("irq-rate-limit","irq"),("unhandled-one-observed","irq"),
                          ("remote-storage","precondition")]:
            self.assertEqual(o.guard_causes(("irq",[dict(failure=code)],1),health),[("irq",kind,code)])
        self.assertIn(("irq","telemetry","missing-baseline"),o.guard_causes(("irq",[],0),health))
        self.assertIn(("irq","telemetry","missing-channel"),o.guard_causes(health))

    def test_off(self):
        lines = [f"{k}: 9" for k in o.MIB_NAMES]
        for extra in ("c0_napi_polls: 0","good_frames_sent: 2","rx_overrun: -1"):
            with self.assertRaises(ValueError):
                o.parse_off(lines+[extra])
        with self.assertRaises(ValueError):
            o.parse_off(lines[1:])
        def point(i):
            data = dict(coherent=True,degraded=0,ext4_errors=0,clk_tck=100,mem_available_kib=100,
                        uptime=i,uptime_end=i+.01,cpu=[40*i,0,0,40*i,10*i,5*i,5*i,0],
                        port_eth0=dict(o.parse_off(lines),**dict.fromkeys(o.ERRORS,0),
                                       irq=50*i,good_frames_received=250*i,good_frames_sent=80*i),
                        irq=dict(eth=50*i,storage=20*i,cesa=i))
            return o.endpoint(data,dict(irq=50*i,nas_uptime_cs=100*i,host_send_s=i,client_s=i+.2),
                              dict(eth=30,storage=35,cesa=37))
        a,b = point(1),point(2)
        r = o.counters(a,b,2*m.MIB,0)
        self.assertEqual((r["cpu_ns"],r["cpu_ns_per_rx_frame"],r["cpu_ns_per_rx_mib"],
                          r["cpu_ns_per_tx_mib"],r["tx_frames_per_s"],r["polls"]),
                         (500000000,2000000,250000000,None,80,None))
        self.assertEqual(r["irq"],{"30":50,"35":20,"37":1})
        b["ethernet"]["rx_discard"] += 2
        observed = o.counters(a,b,0,0)
        self.assertEqual(observed["rx_discard"],2)
        self.assertEqual(observed["eth_delta"]["rx_discard"],2)
        self.assertEqual(observed["loss"],[])
        for name in o.ERRORS:
            item = deepcopy(b)
            item["ethernet"][name] += 1
            self.assertEqual(o.counters(a,item,0,0)["loss"],[name])
        b["ethernet"]["rx_overrun"] += 1
        self.assertEqual(o.counters(a,b,0,0)["loss"],["rx_overrun"])
        with self.assertRaises(ValueError):
            o.counters(b,a,0,0)

    def test_file(self):
        src,dst = self.path/"src",self.path/"dst"
        src.write_bytes(b"abcdef")
        dst.write_bytes(b"abcde")
        r = o.prefix(dst,src,[(11,2),(15,4),(16,5)],10,15)
        self.assertEqual((r["smb_bytes"],r["smb_post_cutoff_bytes"],r["between_progress_ns"]),(4,1,4))
        dst.write_bytes(b"abcd!")
        bad = o.prefix(dst,src,[(11,2),(15,4)],10,15)
        self.assertFalse(bad["integrity"])
        dst.write_bytes(b"a!cde")
        self.assertIsNone(o.prefix(dst,src,[(11,2)],10,15)["smb_verified_bytes"])
        self.assertIsNone(o.prefix(dst,src,[],10,15)["smb_first_progress_ns"])

    def test_batch(self):
        data = closed(self.path)
        files,index = x.build(data)
        self.assertEqual(index["data"]["manifest"],m.sha(files["manifest.json"]))
        row = json.loads(files["windows.jsonl"].splitlines()[0])
        self.assertEqual((row["smb_bytes"],row["smb_verified_bytes"],row["smb_post_cutoff_bytes"]),(9,9,3))
        self.assertIsNone(data["tcp"][1]["delta"])
        self.assertFalse(json.loads(files["manifest.json"])["fit_allowed"])
        for which in ("guard","order","provider","prefix","socket","digest","dup","kind"):
            d = deepcopy(data)
            r = d["windows"][0]
            if which=="guard": r["guard_causes"]=["irq-rate-limit"]
            if which=="order": d["windows"].reverse()
            if which=="provider": r["provider"]="cesa"
            if which=="prefix": r["clients_detail"]["smb1"]["smb_bytes"]=8
            if which=="socket": d["tcp"].pop()
            if which=="digest": r["clients_detail"]["smb2"]["digest_expected"]="0"*64
            if which=="dup": d["tcp"].append(d["tcp"][0])
            if which=="kind": d["source_kind"]="physical"
            with self.assertRaises(ValueError,msg=which):
                x.build(d)

    def test_retry(self):
        d = closed(self.path)
        d["windows"][0]["after"]["ethernet"]["rx_discard"]=2
        d["batch_id"]=d["session_id"]+"-02"
        with self.assertRaises(ValueError):
            x.build(d)
        d["source_sha256"]["previous_manifest"]="f"*64
        files,_ = x.build(d)
        row = json.loads(files["windows.jsonl"].splitlines()[0])
        self.assertEqual(row["rx_discard"],2)
        self.assertEqual(row["loss"],[])
        self.assertEqual(row["session_id"],d["session_id"])
        self.assertEqual(row["acquisition_id"],d["batch_id"])
        d["tcp"][0]["acquisition_id"]=d["session_id"]+"-01"
        with self.assertRaises(ValueError):
            x.build(d)

    def test_stop(self):
        d = closed(self.path)
        d["windows"] = d["windows"][:2]
        d["tcp"] = d["tcp"][:3]
        with self.assertRaises(ValueError):
            x.build(d)
        d["windows"][1].update(status="telemetry_loss",stop_reason="heartbeat-expired")
        files,_ = x.build(d)
        self.assertEqual(len(json.loads(files["manifest.json"])["not_started"]),6)
        self.assertEqual(len(files["windows.jsonl"].splitlines()),2)


if __name__=="__main__":
    unittest.main()
