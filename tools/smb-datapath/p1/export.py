# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-06 additive P1 projection. No transport. Read only closed private batches."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import sys

import account

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"qualification-8m"))
import exchange as x
import observed
sys.path.pop(0)
sys.path.insert(0, str(HERE.parents[2]/"docs/evidence/v1.91-rc1/tools/smb-datapath/provider"))
from counterproof import reduce_get
sys.path.pop(0)
from exchange import require, read, encode, sha

CAP, SIZE = 120*1024, 16*x.MIB
BASE = "f5d0fb125865539cc2de4867d8305f29dbcf39e2"
NATIVE = "P1 page=4096 pages=31 child_absent=31 parent_zero=122976"
ORDER = [("software","stock"),("software","reuse"),("afalg","reuse"),("afalg","stock")]
ASSETS = {name:digest for digest,name in
          (line.split() for line in (HERE/"arm.sha256").read_text().splitlines())}
ARTIFACTS = ("closure_p1.py closure.py account.py guard.py fault_runner.py wire8.py preflight.py "
             "pace.py matched.py isolate.py counterproof.py").split()
COMMON = ["case.json","attempt.json","negotiate.json","session.json"]
DIAG = ["proof.json","trace.txt","p1.csv"]
TIMED = ["phases.jsonl","events.jsonl","telemetry-1.json","tcp-1.json","schedule.jsonl","p1-fixed.json"]


def plans():
    schedule = {}
    for series in ("proof","end"):
        for i,(provider,mode) in enumerate(ORDER,1):
            schedule[f"closure-p1-{series}-{i}"] = [
                dict(stage="p1-diag",probe="probe",tx=mode,provider=provider,pair=(i+1)//2,
                     order=(i-1)%2+1,series=series,get_bytes=SIZE,cap=CAP,offer=None)]
    for block in (1,2):
        pairs = ORDER if block == 1 else [ORDER[i] for i in (1,0,3,2)]
        schedule[f"closure-p1-fixed-{block}"] = [
            dict(stage="p1-fixed",probe="clean",tx=mode,provider=provider,
                 arm=provider+"-"+mode,pair=(i+1)//2,order=(i-1)%2+1,cap=CAP,offer=8,
                 block=block,comparison="reuse-stock",observed=True,
                 get_offsets_s=[2,22,42],get_bytes=SIZE,planned_bytes=3*SIZE,seconds=60)
            for i,(provider,mode) in enumerate(pairs,1)]
    schedule["closure-p1-pace"] = [dict(p,stage="p1-pace",get_offsets_s=list(range(2,60,2)),
                                         interval_s=2,get_bytes=CAP,planned_bytes=29*CAP)
                                   for p in schedule["closure-p1-fixed-1"]]
    return schedule


def identity(batch,index,p):
    group = batch.rsplit("-",1)[0] if "series" in p else batch
    return dict(session_id=batch,run_id=f"r{index}",window_id="w1",
                pair_id=f"{group}-{p['pair']}",pair_order=p["order"],stage=p["stage"],
                tx_profile=p["tx"],provider_requested=p["provider"],read_max_bytes=CAP,
                nfs_offer_Bps=(p["offer"] or 0)*x.MIB,internal_probes=p["probe"]=="probe")


def profile(case,p,index):
    config,neg,sess = [read(case/f) for f in ("case.json","negotiate.json","session.json")]
    require(config["kernel_notes_sha256"] == x.KERNEL and config["sequence"] == index and
            config["rx_usec"] == 250 and config["tx_usec"] == 0 and
            all(config[k] == v for k,v in p.items() if k != "probe"),"profile")
    require(neg["negotiated_read_write_trans"][0] == CAP and neg["dialect"] == "3.1.1" and
            neg["server_requires_signing"] and sess["trees"] == sess["ccm128"] == sess["cmac"] == 1,
            "negotiation or protected tree")


def diagnostic(case,row,p):
    record = read(case/"proof.json")
    receipt = read(case/"attempt.json")
    wire = record["wire"]
    require(receipt["verified_bytes"] == wire["verified_bytes"] == SIZE and
            wire["single_read_geometry_matches"] and wire["read_cap_bytes"] == CAP and
            wire["direction"] == "nas-to-client" and wire["transform_overhead_bytes"] == 52 and
            record["worker_profile_verified"] is True, "worker, geometry or GET")
    data = (case/"p1.csv").read_bytes()
    trace = (case/"trace.txt").read_bytes()
    require(data.endswith(b"\n") and sha(data)==record["csv_sha256"] and
            sha(trace)==record["provider_sha256"],"diagnostic logs")
    result = account.reduce_log(csv.reader(data.decode("ascii").splitlines()),account.lengths(SIZE),p["tx"])
    require(result == record["account"],"site totals")
    hist = x.geometry(CAP)
    require(wire["message_bytes_histogram"] == hist and
            not (set(hist) & (set(wire["client_message_bytes_histogram"]) |
                              set(wire["server_control_bytes_histogram"]))),"ambiguous size")
    proof = reduce_get(trace,arm=p["provider"],read_cap_bytes=CAP,verified_bytes=SIZE,
                       message_bytes_histogram=hist,env_verified=True,binary_verified=True,isolated=True,
                       client_message_bytes_histogram=wire["client_message_bytes_histogram"])
    hw = p["provider"] == "afalg"
    require(proof==record["proof"] and proof["provider_actual"] == ("cesa" if hw else "nettle")
            and proof["cesa_ops"] == (137 if hw else 0) and proof["fallback_ops"]==0,"provider")
    start,end = receipt["client_start_ns"],receipt["client_end_ns"]
    require(x.uint(start) and x.uint(end) and start < end, "client brackets")
    reuse = p["tx"] == "reuse"
    n = result["model"]["calls"]
    row.update(status="success",integrity=True,md_state="idle",nfs_bytes=0,smb_bytes=SIZE,
               smb_verified_bytes=SIZE,negotiated_read_bytes=CAP,read_actual_bytes=CAP,
               client_start_ns=start,client_end_ns=end,provider=proof["provider_actual"],
               provider_evidence="trace_and_wire" if hw else "binary_and_selector",
               cesa_ops=proof["cesa_ops"],fallback_ops=0,tx_message_bytes_histogram=hist,
               explicit_copy_bytes=result["model"]["copies_B"],scratch_peak_bytes=123008,
               p1=dict(log_complete=True,route_verified=True,thread=result["sum_cpu_ns_minflt"],
                       first=result["first"],unit_pair=["cpu_ns","minflt"],calls=n,
                       maps=int(reuse),reuses=n-1 if reuse else 0,
                       realloc_requests=n if reuse else 3*n,
                       extra_wipe_bytes=result["model"]["wipe_p1_B"] if reuse else 0,
                       accounting="source_model_for_confirmed_routes"))
    return x.complete(row)


def worker(phase,attempt,check,p):
    a,b = phase["worker_before"],phase["worker_after"]
    require(all(a[k] == b[k] for k in ("master","pid","start")) and
            check["verified"] is True and check["profile"]==p and check["points"]==2,
            "changed worker")
    points=[]
    for src in (a,b):
        values=x.take(src,"clk_tck user system minflt majflt rss_kib uptime_ns uptime_end_ns send_ns reply_ns")
        require(values["clk_tck"]==100 and values["uptime_ns"]<=values["uptime_end_ns"]
                and values["send_ns"] < values["reply_ns"], "endpoint")
        for group,keys in (("status_kib","VmRSS VmHWM RssAnon RssFile RssShmem VmSwap VmData"),
                           ("vmstat","pswpin pswpout pgscan_direct pgsteal_direct pgmajfault oom_kill "
                                     "workingset_refault_anon workingset_refault_file"),
                           ("pressure_total_us","some full"),
                           ("memory_kib","MemAvailable SwapFree SwapTotal")):
            optional={k:src.get(group,{}).get(k) for k in keys.split()}
            require(all(v is None or x.uint(v) for v in optional.values()),"memory counters")
            values[group]={k:v for k,v in optional.items() if v is not None}
        if "threads" in src:
            values.update(x.take(src,"threads cminflt cmajflt cutime cstime"))
        require(values["status_kib"]["VmRSS"]==values["rss_kib"],"worker RSS")
        points.append(values)
    delta={k:b[k]-a[k] for k in ("user","system","minflt","majflt")}
    cpu=(delta["user"]+delta["system"])*10**7
    claimed=phase["worker"]
    require(a["reply_ns"]<=x.ns(phase["start"])<x.ns(phase["end"])<=b["send_ns"]
            and a["uptime_end_ns"]<b["uptime_ns"] and min(delta.values())>=0 and cpu>0
            and all(check["delta"][k]==v for k,v in delta.items())
            and claimed==attempt["worker"] and claimed["same_tree_worker"] and
            claimed["worker_cpu_ns"]==cpu and claimed["minor_faults"]==delta["minflt"]
            and claimed["major_faults"]==delta["majflt"] and
            claimed["delta_ticks"]==[delta["user"],delta["system"]],"worker accounting")
    return dict(points=points,worker_cpu_ns=cpu,worker_continuous=True,**delta)


def get(case,index,a,p,start):
    size=p["get_bytes"]
    planned=start+p["get_offsets_s"][index-1]*10**9
    times=x.take(a,"planned_ns sent_ns flushed_ns pull_begin_ns pull_end_ns verified_ns first_submit_ns")
    require(abs(a["planned_ns"]-planned)<=1 and a["decision"]=="submit" and
            a["planned_ns"]<=a["sent_ns"]<=a["flushed_ns"]<=a["planned_ns"]+250000000 and
            a["sent_ns"]<=a["pull_begin_ns"]<=a["pull_end_ns"]<=a["verified_ns"] and
            a["local_bytes"]==size and a["digest_match"] is True,"GET receipt")
    events=[]
    sinks=[a["sent_ns"]]
    last=a["pull_begin_ns"]
    with (case/f"get-{index:02d}.csv").open() as f:
        for record in csv.DictReader(f):
            kind=record["event"]
            if kind not in ("submit","recv","sink"):
                continue
            t=int(record["end_ns"])
            require(last<=t<=a["pull_end_ns"] and int(record["status"])==0,"GET order")
            if kind=="submit":
                require(int(record["cipher_id"])==1 and int(record["max_read"])==CAP,"GET profile")
                if not events:
                    require(int(record["start_ns"])==a["first_submit_ns"],"submission")
            elif kind=="sink":
                sinks.append(t)
            events.append([kind,t]+[int(record[k]) for k in ("seq","offset","length","result")])
            last=t
    stats=observed.read_stats(events,a["sent_ns"])
    expected=dict(Counter(str(n-80) for n in account.lengths(size)))
    require(stats["read_lengths"]==expected==a["read_lengths"] and stats["pending_requests"]==0 and
            stats["contiguous_bytes"]==stats["sink_bytes"]==size and
            a["first_sink_ns"]==sinks[1] and a["last_sink_ns"]==sinks[-1],"GET bytes")
    return dict(times,**stats,first_sink_ns=sinks[1],last_sink_ns=sinks[-1],
                max_contiguous_gap_ns=max(b-a for a,b in zip(sinks,sinks[1:])))


def timed(case,identity,p):
    row,phase=x.observed(case,identity)
    attempt=read(case/"attempt.json")
    require(phase["seconds"]==60 and phase["schedule_met"] and phase["smb"]["digest_match"]
            and attempt["eligible"] and phase["nfs"]["verified"] and
            attempt["verified_bytes"]==row["smb_bytes"]==p["planned_bytes"] and
            attempt["nfs_verified_bytes"]==phase["nfs"]["delivered_bytes"]==row["nfs_bytes"] and
            x.uint(row["nfs_bytes"]),"timed work")
    w=worker(phase,attempt,read(case/"p1-fixed.json"),p)
    entries=(case/"schedule.jsonl").read_bytes().splitlines()
    require(len(entries)==len(p["get_offsets_s"]),"GET coverage")
    gets=[get(case,i,x.decode(line),p,row["start_ns"]) for i,line in enumerate(entries,1)]
    require(all(a["verified_ns"]<=b["sent_ns"] for a,b in zip(gets,gets[1:])) and
            gets[-1]["pull_end_ns"]<=row["start_ns"]+60*10**9+1,"overlap")
    gaps=[g["max_read_gap_ns"] for g in gets if g["max_read_gap_ns"] is not None]
    row.update(status="success",integrity=True,smb_verified_bytes=row["smb_bytes"],
               worker=w,worker_cpu_ns=w["worker_cpu_ns"],provider_evidence="separate_diagnostic",
               negotiated_read_bytes=CAP,read_actual_bytes=CAP,gets=gets,
               first_read_ns=gets[0]["first_read_ns"],max_read_gap_ns=max(gaps) if gaps else None,
               smb_max_pause_ns=max(g["max_contiguous_gap_ns"] for g in gets),
               p1=dict(route_verified=False,accounting="conditional_model_only",
                       model=account.model(account.lengths(p["get_bytes"])*len(gets)),
                       read_sectors=x.take(phase,"md_read_sectors")["md_read_sectors"]))
    missing=row.setdefault("missing_reason",{})
    missing["provider"]="probe_off"
    if not gaps:
        missing["max_read_gap_ns"]="one_read_per_get"
    ids={k:row[k] for k in ("session_id","run_id","window_id")}
    return x.complete(row),x.flows(case,ids)


def project(source,batch):
    schedule=plans()[batch]
    require(not (source/"scope.private.json").exists() and
            not list(source.glob("case-*/trace.private.json")) and
            read(source/"cleanup.json")["verified"] is True,"open or unverified scope")
    require(read(source/"run.json")["plan"]==schedule,"wrong plan")
    prov=read(source/"p1-provenance.json")
    require(prov["build"]==ASSETS and set(prov["sha256"])==set(ARTIFACTS),"build or source list")
    sources={"artifact-"+k:v for k,v in prov["sha256"].items()}
    sources.update({"arm-"+Path(k).name:v for k,v in ASSETS.items()})
    refs=prov["proof_refs"]
    diag=schedule[0]["stage"]=="p1-diag"
    require(len(refs)==(0 if diag else 4),"preflight references")
    sources.update({f"diagnostic-{i}":v for i,v in enumerate(refs,1)})
    for name in ("run.json","cleanup.json","p1-provenance.json","close-provenance.json","native.json"):
        sources[name]=sha((source/name).read_bytes())
    gate=read(source/"native.json")
    bounds=x.take(gate,"begin_ns end_ns")
    ok=gate["ok"]
    require(type(ok) is bool and bounds["begin_ns"]<bounds["end_ns"] and
            gate["expected_sha256"]==ASSETS["native.arm"] and (not ok or gate["result"]==NATIVE),
            "native receipt")
    native=dict(bounds,verified=ok)
    if ok:
        native.update(page_bytes=4096,absent_pages=31,parent_zero_bytes=122976)
    cases=sorted(source.glob("case-*"))
    require(len(cases)<=len(schedule) and (ok or not cases),"unexpected cases")
    rows,flows=[],[]
    if not cases:
        row=identity(batch,1,schedule[0])
        row.update(stage="preflight",status="interrupted",integrity=None,
                   smb_bytes=None,smb_verified_bytes=None,nfs_bytes=None,
                   stop_reason="no_case" if ok else "native_gate_failed")
        row["missing_reason"]={k:"not_started" for k,v in row.items() if v is None}
        rows.append(x.complete(row))
    for i,case in enumerate(cases,1):
        p=schedule[i-1]
        require(case.name==f"case-{i:02d}","missing earlier case")
        names=COMMON+(DIAG if diag else TIMED)
        names+= [f"get-{j:02d}.csv" for j in range(1,len(p.get("get_offsets_s",[]))+1)]
        absent=[]
        for name in names:
            if (case/name).is_file():
                sources[f"r{i}-{name}"]=sha((case/name).read_bytes())
            else:
                absent.append(name)
        row=identity(batch,i,p)
        attempt=read(case/"attempt.json") if "attempt.json" not in absent else {}
        if attempt.get("status")=="interrupted" or absent:
            row.update(status="interrupted",stop_reason="missing_files" if absent else "case_incomplete",
                       absent=absent,integrity=None,smb_bytes=None,smb_verified_bytes=None,nfs_bytes=None)
            if diag:
                row["diagnostic_lines"]=len((case/"p1.csv").read_bytes().splitlines()) if "p1.csv" not in absent else 0
            elif (case/"confirm-stop.json").is_file():
                receipt=(case/"confirm-stop.json").read_bytes()
                state=x.decode(receipt)
                require(set(state)=={"client_poll","cancelled","trace_present"} and
                        all(type(state[k]) is bool for k in ("cancelled","trace_present")) and
                        (state["client_poll"] is None or type(state["client_poll"]) is int),
                        "unexpected failure metadata")
                sources[f"r{i}-confirm-stop.json"]=sha(receipt)
                if state["client_poll"] is None:
                    state["missing_reason"]={"client_poll":"still_running_at_sample"}
                row.update(stop_reason="confirm_tree",confirm_stop=state)
            row["missing_reason"]={k:"incomplete" for k,v in row.items() if v is None}
            rows.append(x.complete(row))
            continue
        require(attempt["status"]=="observed","unknown completion")
        profile(case,p,i)
        if diag:
            rows.append(diagnostic(case,row,p))
        else:
            result,sockets=timed(case,row,p)
            rows.append(result)
            flows.extend(sockets)
    return rows,flows,sources,native


def validate(batch,rows,flows,native):
    schedule=plans()[batch]
    require(0<len(rows)<=len(schedule),"attempt count")
    prior=0
    expected=set()
    for i,row in enumerate(rows,1):
        p=schedule[i-1]
        ident=identity(batch,i,p)
        if row["stage"]=="preflight":
            require(len(rows)==1 and row["status"]=="interrupted","preflight status")
            ident.update(stage="preflight")
        require(all(row[k]==v for k,v in ident.items()) and
                set(row["missing_reason"])=={k for k,v in row.items() if v is None},"identity or missingness")
        if row["status"]=="interrupted":
            require(row["integrity"] is row["smb_bytes"] is row["smb_verified_bytes"] is None,
                    "incomplete observations")
            continue
        require(native["verified"] and row["status"]=="success" and row["integrity"] and
                row["smb_bytes"]==row["smb_verified_bytes"]==p.get("planned_bytes",SIZE),"verified bytes")
        detail=row["p1"]
        if p["stage"]=="p1-diag":
            reuse=p["tx"]=="reuse"
            m=account.model(account.lengths(SIZE))
            require(detail["log_complete"] and detail["route_verified"] and detail["calls"]==137 and
                    detail["reuses"]==(136 if reuse else 0) and detail["maps"]==int(reuse) and
                    detail["extra_wipe_bytes"]==(m["wipe_p1_B"] if reuse else 0) and
                    detail["realloc_requests"]==(137 if reuse else 411) and
                    row["provider"]==("cesa" if p["provider"]=="afalg" else "nettle") and
                    row["explicit_copy_bytes"]==m["copies_B"] and row["tx_message_bytes_histogram"]==x.geometry(CAP),
                    "diagnostic counts")
            for values in (detail["thread"],detail["first"]):
                if reuse:
                    require([sum(values[k][j] for k in account.STAGES) for j in (0,1)]==values["total"],
                            "stage totals")
            continue
        w=row["worker"]
        a,b=w["points"]
        require(prior<=row["start_ns"]<row["end_ns"] and
                all(w[k]==b[k]-a[k] for k in ("user","system","majflt","minflt")) and
                row["worker_cpu_ns"]==w["worker_cpu_ns"]==(w["user"]+w["system"])*10**7 and
                len(row["gets"])==len(p["get_offsets_s"]) and row["provider"] is None and
                row["coverage_ns"]==row["useful_ns"]==60*10**9,"worker or timing")
        computed=x.counters(row["before"],row["after"])|x.percentiles(row["dashboard"])
        require(all(row[k]==v for k,v in computed.items()),"system telemetry")
        prior=row["end_ns"]
        expected.update((row["run_id"],proto) for proto in ("smb","nfs"))
    for s in flows:
        pair=(s["run_id"],s["protocol"])
        require(s["session_id"]==batch and s["window_id"]=="w1" and pair in expected and
                s["first_ns"]<s["last_ns"],"flow identity")
        expected.remove(pair)
        if s["continuous"]:
            require(s["delta"]=={k:s["after"][k]-s["before"][k] for k in x.TCP.split()},"flow counters")
        else:
            require(s["before"] is s["after"] is s["delta"] is None,"discontinuous flow")
    require(not expected,"TCP coverage")


def package(batch,rows,flows,sources,native):
    validate(batch,rows,flows,native)
    require(all(re.fullmatch(r"[a-f0-9]{64}",v) for v in sources.values()),"source digests")
    windows,tcp=(b"".join(map(encode,items)) for items in (rows,flows))
    m=x.metadata(batch,rows,sources,windows,tcp)
    m.update(source_base=BASE,timing_eligible=False,planned_windows=len(plans()[batch]),
             native_check=native,successful_windows=sum(r["status"]=="success" for r in rows),
             uncertainty=dict(counter_tick_ns=10**7,alignment="no_cross_clock_conversion",
                              diagnostic_cpu="thread_only_observer_included",
                              worker_memory="two_endpoints_no_pss"),
             probes="p1_and_provider_if_afalg" if rows[0]["internal_probes"] else "client_trace_only",
             attribution="separate_diagnostic" if not rows[0]["internal_probes"] else "per_window")
    return {"manifest.json":encode(m),"windows.jsonl":windows,"tcp.jsonl":tcp}


def load(folder):
    m=read(folder/"manifest.json")
    rows,flows=([x.decode(line) for line in (folder/name).read_bytes().splitlines()]
                for name in ("windows.jsonl","tcp.jsonl"))
    files=package(m["batch_id"],rows,flows,m["source_sha256"],m["native_check"])
    require(all((folder/k).read_bytes()==v for k,v in files.items()),"export mismatch")
    return rows


def create(folder,batch,source):
    files=package(batch,*project(source,batch))
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    for name,payload in files.items():
        (folder/name).write_bytes(payload)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--create",choices=plans())
    parser.add_argument("--source",type=Path)
    args=parser.parse_args()
    require(bool(args.create)==bool(args.source),"need --create and --source together")
    if args.create:
        create(args.folder,args.create,args.source)
    print(dict(Counter(row["status"] for row in load(args.folder))))
