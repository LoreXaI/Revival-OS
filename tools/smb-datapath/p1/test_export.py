"""Synthetic file-only tests of the P1 publisher and fail-closed paths."""
import csv
from pathlib import Path
import tempfile
import unittest

import export as e
from export import x


def write(path,value):
    path.write_bytes(x.encode(value))


def common(root,batch):
    schedule=e.plans()[batch]
    proof=schedule[0]["stage"]=="p1-diag"
    write(root/"run.json",dict(plan=schedule))
    write(root/"cleanup.json",dict(verified=True))
    write(root/"close-provenance.json",{})
    write(root/"p1-provenance.json",dict(build=e.ASSETS,sha256=dict.fromkeys(e.ARTIFACTS,"a"*64),
                                         proof_refs=[] if proof else ["b"*64]*4))
    write(root/"native.json",dict(ok=True,result=e.NATIVE,begin_ns=1,end_ns=2,
                                   expected_sha256=e.ASSETS["native.arm"]))


def case(root,p):
    folder=root/"case-01"
    folder.mkdir()
    write(folder/"case.json",dict(p,sequence=1,kernel_notes_sha256=x.KERNEL,rx_usec=250,tx_usec=0))
    write(folder/"session.json",dict(ccm128=1,cmac=1,trees=1))
    write(folder/"negotiate.json",dict(dialect="3.1.1",server_requires_signing=True,
                                        negotiated_read_write_trans=[e.CAP]))
    return folder


def diagnostic(folder,p):
    sizes=e.account.lengths(e.SIZE)
    trace=b""
    if p["provider"]=="afalg":
        trace=b"".join(f"encrypt {n}\n".encode() for n in sizes)
    hist=x.geometry(e.CAP)
    wire=dict(verified_bytes=e.SIZE,single_read_geometry_matches=True,read_cap_bytes=e.CAP,
              direction="nas-to-client",transform_overhead_bytes=52,message_bytes_histogram=hist,
              client_message_bytes_histogram={"64":1},server_control_bytes_histogram={"128":1})
    proof=e.reduce_get(trace,arm=p["provider"],read_cap_bytes=e.CAP,verified_bytes=e.SIZE,
                       message_bytes_histogram=hist,client_message_bytes_histogram={"64":1},
                       env_verified=True,binary_verified=True,isolated=True)
    (folder/"trace.txt").write_bytes(trace)
    reuse=p["tx"]=="reuse"
    raw=[]
    for i,n in enumerate(sizes):
        route=("new" if i==0 else "reuse") if reuse else "stock"
        samples="1,0,2,1,3,1,4,1,5,1,6,1" if reuse else "1,0,0,0,0,0,0,0,0,0,6,1"
        raw.append(f"{route},{n},0,{samples}\n")
    data="".join(raw).encode()
    (folder/"p1.csv").write_bytes(data)
    result=e.account.reduce_log(csv.reader(raw),sizes,p["tx"])
    write(folder/"proof.json",dict(account=result,proof=proof,wire=wire,csv_sha256=x.sha(data),
                                  provider_sha256=x.sha(trace),worker_profile_verified=True))
    write(folder/"attempt.json",dict(status="observed",verified_bytes=e.SIZE,
                                     client_start_ns=11,client_end_ns=22))


def timed(folder,p):
    t=10**9
    start=10*t
    delta=dict(user=10,system=20,minflt=5,majflt=0)
    w=dict(same_tree_worker=True,worker_cpu_ns=300000000,minor_faults=5,major_faults=0,delta_ticks=[10,20])
    a=dict(master=444,pid=555,start=123,clk_tck=100,rss_kib=3,status_kib={"VmRSS":3},
           uptime_ns=t,uptime_end_ns=t+1,send_ns=t,reply_ns=t+1,
           vmstat={},memory_kib={},**dict.fromkeys(delta,0))
    b=dict(a,uptime_ns=80*t,uptime_end_ns=80*t+1,send_ns=80*t,reply_ns=80*t+1,**delta)
    def snap(at):
        return dict(sync_action="idle",coherent=True,degraded=False,ext4_errors=0,clk_tck=100,
                    port_eth0=dict.fromkeys(x.PORT.split(),0),irq=dict(storage=0,eth=0,cesa=0),
                    cpu=[at]*8,mem_available_kib=999,uptime=at,uptime_end=at)
    write(folder/"phases.jsonl",dict(start=10,end=70,stage="closed",status="observed",seconds=60,
          before=snap(5),after=snap(90),smb_bytes=p["planned_bytes"],nfs_bytes=4321,
          nfs=dict(delivered_bytes=4321,verified=True),smb=dict(digest_match=True),
          cache_before={},cache_after={},schedule_met=True,worker=w,worker_before=a,worker_after=b,
          md_read_sectors=0))
    (folder/"events.jsonl").write_bytes(b"".join(x.encode(dict(marker="ethernet-endpoint",irq=0,
             nas_uptime_cs=i*100,host_send_s=i,client_s=i)) for i in (5,90)))
    write(folder/"attempt.json",dict(status="observed",eligible=True,verified_bytes=p["planned_bytes"],
                                    nfs_verified_bytes=4321,worker=w))
    write(folder/"p1-fixed.json",dict(verified=True,points=2,profile=p,delta=delta))
    write(folder/"telemetry-1.json",[dict(start_s=11,ms=15)])
    write(folder/"tcp-1.json",dict(services={k:dict(status="missing") for k in ("smb","nfs")},points=[
        {key:dict(nas_us=u,sockets={str(u):{}}) for key in ("smb","nfs")} for u in (100,200)]))
    schedule=[]
    size=p["get_bytes"]
    for i,offset in enumerate(p["get_offsets_s"],1):
        sent=start+t*offset
        lines=["event,start_ns,end_ns,seq,offset,length,result,status,cipher_id,max_read\n"]
        left=size
        seq=0
        while left:
            seq+=1
            d=min(e.CAP,left)
            for k,kind in enumerate(("submit","recv","sink")):
                c=sent+3*seq+k
                lines.append(f"{kind},{c},{c},{seq},{size-left},{d},{d},0,1,{e.CAP}\n")
            left-=d
        (folder/f"get-{i:02d}.csv").write_text("".join(lines))
        schedule.append(x.encode(dict(planned_ns=sent,sent_ns=sent,flushed_ns=sent,
                        pull_begin_ns=sent,pull_end_ns=c,verified_ns=c+1,decision="submit",
                        first_submit_ns=sent+3,first_sink_ns=sent+5,last_sink_ns=c,
                        digest_match=True,local_bytes=size,
                        read_lengths=dict(e.Counter(str(n-80) for n in e.account.lengths(size))))))
    (folder/"schedule.jsonl").write_bytes(b"".join(schedule))


class TestP1(unittest.TestCase):
    def setUp(self):
        holder=tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root=Path(holder.name)

    def test_proof(self):
        for i in range(1,5):
            batch=f"closure-p1-proof-{i}"
            private=self.root/str(i)
            private.mkdir()
            p=e.plans()[batch][0]
            common(private,batch)
            folder=case(private,p)
            diagnostic(folder,p)
            e.create(private/"out",batch,private)
            r,=e.load(private/"out")
            self.assertEqual(r["p1"]["calls"],137)
            (folder/"p1.csv").write_bytes(b"bad")
            with self.assertRaises(ValueError):
                e.project(private,batch)
            write(folder/"attempt.json",dict(status="interrupted"))
            rows,*_=e.project(private,batch)
            self.assertEqual(rows[0]["status"],"interrupted")
            self.assertIsNone(rows[0]["smb_bytes"])

    def test_native(self):
        batch="closure-p1-proof-1"
        common(self.root,batch)
        write(self.root/"native.json",dict(ok=False,expected_sha256=e.ASSETS["native.arm"],begin_ns=1,end_ns=2))
        e.create(self.root/"out",batch,self.root)
        self.assertEqual(e.load(self.root/"out")[0]["stop_reason"],"native_gate_failed")
        (self.root/"scope.private.json").touch()
        with self.assertRaises(ValueError):
            e.project(self.root,batch)

    def test_fixed(self):
        for batch in ("closure-p1-fixed-1","closure-p1-pace"):
            private=self.root/batch
            private.mkdir()
            p=e.plans()[batch][0]
            common(private,batch)
            folder=case(private,p)
            timed(folder,p)
            target=private/"out"
            e.create(target,batch,private)
            r,=e.load(target)
            self.assertEqual(r["worker_cpu_ns"],300000000)
            self.assertIsNone(r["provider"])
            self.assertNotIn(b'"pid"',(target/"windows.jsonl").read_bytes())
            self.assertNotIn(b'"sockets"',(target/"tcp.jsonl").read_bytes())
            path=folder/"phases.jsonl"
            s=x.read(path)
            s["worker_before"]["pid"]+=1
            write(path,s)
            with self.assertRaises(ValueError):
                e.project(private,batch)
            path=target/"windows.jsonl"
            path.write_bytes(path.read_bytes()+b" ")
            with self.assertRaises(ValueError):
                e.load(target)

    def test_confirm_stop(self):
        batch="closure-p1-fixed-2"
        common(self.root,batch)
        p=e.plans()[batch][0]
        folder=case(self.root,p)
        write(folder/"attempt.json",dict(status="interrupted"))
        row=e.project(self.root,batch)[0][0]
        self.assertNotIn("confirm_stop",row)
        receipt=folder/"confirm-stop.json"
        for poll in (None,1,-9):
            state=dict(client_poll=poll,cancelled=poll is None,trace_present=False)
            write(receipt,state)
            row=e.project(self.root,batch)[0][0]
            self.assertEqual(row["stop_reason"],"confirm_tree")
            self.assertEqual(row["confirm_stop"]["client_poll"],poll)
            self.assertIsNone(row["smb_bytes"])
        write(receipt,dict(state,unexpected="opaque"))
        with self.assertRaises(ValueError):
            e.project(self.root,batch)

class TestPublicArchive(unittest.TestCase):
    def test_receipt_and_timeline(self):
        context=x.read(e.HERE/"fixed-1-context.json")
        base=e.HERE/"sim06"
        folder=base/context["session_id"]
        for name,field in (("manifest.json","manifest_sha256"),("windows.jsonl","windows_sha256")):
            self.assertEqual(x.sha((folder/name).read_bytes()),context[field])
        first,second,stopped=e.load(folder)
        self.assertEqual([r["status"] for r in (first,second,stopped)],["success","success","interrupted"])
        self.assertNotIn("confirm_stop",stopped)
        self.assertEqual(context["decisions"][0]["runs"],[first["run_id"],second["run_id"]])
        timing=context["utc_estimate"]

        def ms(clock):
            h,m,s=clock.split(":")
            return (int(h)*3600+int(m)*60)*1000+round(float(s)*1000)

        anchor,final=timing["monotonic_ns"]
        def wall(t):
            return ms(timing["utc_time_of_day"][0])+round((t-anchor)/10**6)
        self.assertEqual(wall(final),ms(timing["utc_time_of_day"][1]))
        for pair,obj,fields in (("r2_window",second,["start_ns","end_ns"]),
                                ("r2_first_get",second["gets"][0],["sent_ns","pull_end_ns"])):
            self.assertEqual([wall(obj[k]) for k in fields],list(map(ms,timing[pair])))
        start,end=map(ms,timing["r2_window"])
        self.assertTrue(all(start<=ms(t)<end for t in context["host_event"]["utc_time_of_day"]))

    def test_public_batches(self):
        base=e.HERE/"sim06"
        manifests={p.name:x.read(p/"manifest.json") for p in base.glob("closure-p1-*")}
        expected=[manifests[f"closure-p1-proof-{i}"]["source_sha256"]["r1-proof.json"] for i in range(1,5)]
        last=0
        for name,m in sorted(manifests.items(),key=lambda item:item[1]["native_check"]["begin_ns"]):
            rows=e.load(base/name)
            self.assertEqual(m["batch_id"],name)
            src=m["source_sha256"]
            for path,digest in e.ASSETS.items():
                self.assertEqual(src["arm-"+Path(path).name],digest)
            if not rows[0]["internal_probes"]:
                self.assertEqual([src[f"diagnostic-{i}"] for i in range(1,5)],expected)
            gate=m["native_check"]
            self.assertTrue(last<=gate["begin_ns"]<gate["end_ns"])
            last=gate["end_ns"]
            for row in rows:
                if row["status"]=="success":
                    a,b=("client_start_ns","client_end_ns") if row["internal_probes"] else ("start_ns","end_ns")
                    self.assertTrue(last<=row[a]<row[b])
                    last=row[b]
