"""Audit B's external cesa-trial-1 packages without changing the historical K5 adapter."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from adapters.holdout import read
from adapters.import_k5 import BASE
from adapters.k5_exchange import ref
from .common import ROOT,blob,code_id,decode,digest,require,stream,write
from .migrate import missing

PREFLIGHT="cesa-preflight-01"
PINS={
    PREFLIGHT:"b12f0e64297ad0def0bf03cfa447c0befedb18c556a42052c6a27d7e1aa57dcf",
    "cesa-same-read-01":"7218cc67fb552d95e6de58ca9ebba0c8b866663ec8ae4f3ebf4441fc0df7fb24",
    "cesa-same-read-02":"20434b09dfec1b9293230b1ea8fded6e62b88fa1cc97a105128e35bc7b018df3",
    "cesa-same-read-03":"b103e1a9ccc73b96048a0f8c6de858fbb7084243100c0179bbd4a9eaea12e409",
    "cesa-matched-01":"2d9eba4920b22db696e36b37eb404f11b1bb108f027a828d677ddd6a318f337e",
    "cesa-aead-diag-01":"cf3a275d531c8fa684c440138cd3ebb9fd51fd1529c09d18e8992ade057266b5",
}
REVISION="389ded37b221669903200be7f369efce8482325c"
MIB=2**20
SAMBA="9131d2989d3b01e17fb86486ccf0ddc3f273c942"
LIBRARIES="docs/evidence/v1.91-rc1/tools/smb-datapath/provider/verify.sh"


def references():
    src=blob(SAMBA,LIBRARIES).decode()
    files={}
    for lib in ("libgnutls.so.30","libnettle.so.8"):
        lines=[s.split() for s in src.splitlines() if s.strip().startswith("check ")
               and s.endswith("/"+lib+'"')]
        require(len(lines)==1 and len(lines[0][1])==64,"r4 library reference")
        files[lib]=lines[0][1]
    return dict(revision=SAMBA,path=LIBRARIES,r4_reference_sha256=files,scope="reference build, not rehashed live")


def children(worker):
    if not worker or worker.get("coverage")!="adjacent_only":
        return None
    samples=worker["records"]
    edges=worker["adjacent"]
    require(worker["clock"]=="nas-monotonic" and worker["samples"]==len(samples)
            and worker["elapsed_ns"]==samples[-1]["begin_ns"]-samples[0]["begin_ns"],"worker clock")
    require(len(edges)==max(0,len(samples)-1) and worker["clk_tck"]==100,"worker coverage")
    ticks=Counter()
    matches=0
    for i,edge in enumerate(edges):
        require((edge["first"],edge["last"])==(i,i+1),"adjacency")
        a,b=({t["ordinal"]:t for t in s["tasks"]} for s in samples[i:i+2])
        both=sorted(k for k in a.keys() & b.keys() if a[k]["role"]==b[k]["role"])
        require(both==edge["matched"],"task identity")
        for ordinal in both:
            if a[ordinal]["role"]!="child":
                continue
            matches+=1
            for key in ("utime","stime"):
                x,y=a[ordinal][key],b[ordinal][key]
                if None in (x,y):
                    return None
                require(y>=x,"tick regression")
                ticks[key]+=(y-x)*10_000_000
    require(matches==worker["child_matches"],"child count")
    if not matches:
        return None
    require(sum(ticks.values())==worker["child_cpu_ns"],"child total")
    return dict(user_ns=ticks["utime"],system_ns=ticks["stime"],total_ns=sum(ticks.values()),
                matched=matches,elapsed_ns=worker["elapsed_ns"],samples=worker["samples"],
                coverage=worker["coverage"],exit_code=worker["exit_code"],missed=worker["missed"],
                unstable=worker["unstable"],observer_cpu_at_last_ns=worker["observer_cpu_at_last_ns"])


def evidence(w,proofs):
    trial=w["cesa_trial"]
    arm=trial["arm"]
    ev=trial["provider_evidence"]
    if ev is None:
        require(w["provider"] is None,"unproven attribution")
        return {"class":"unknown"}
    cap=w["read_max_bytes"]
    require(ev["provider_actual"]==w["provider"],"provider mismatch")
    if trial["mode"] in ("probe","aead_diagnostic"):
        require(ev["binary_verified"] and ev["env_verified"] and ev["isolated"],"unverified probe")
        hist=ev["message_bytes_histogram"]
        require(sum((int(n)-80)*k for n,k in hist.items())==ev["verified_bytes"],"file bytes")
        data=sum(hist.values())
        hw,fb=ev["data_cesa_ops"],ev["data_shape_fallback_ops"]
        if arm=="afalg":
            require(ev["trace_matches"] and hw+fb==data,"incomplete data trace")
            cls="mixed" if hw and fb else "confirmed_cesa" if hw else "confirmed_fallback"
        else:
            require(arm=="software" and hw+fb==0 and w["provider"]=="nettle","software probe")
            cls="forced_software_verified"
        proofs[ev["proof_sha256"]]=(arm,cap)
        return {"class":cls,"control_encrypt_ops":ev["control_encrypt_ops"],"message_histogram":hist,
                "fallback_shape":fb,"hardware":hw,"verified_bytes":ev["verified_bytes"],
                "proof_sha256":ev["proof_sha256"]}
    selector,prior_cap=proofs[ev["proof_reference"]]
    require(selector==arm and ((prior_cap==cap and ev["proof_scope"]=="same_selector_and_cap")
              or (arm=="software" and cap==131072 and ev["proof_scope"]=="selector_only")),"selector mismatch")
    require(ev["trace_whole_connection"] and ev["same_window_start"] is False,"trace interval")
    target=cap+80
    counts=Counter()
    for op in ev["operations"]:
        key=(op["event"],op["bytes"])
        require(key not in counts and op["count"]>0,"operation count")
        counts[key]=op["count"]
    success=counts["encrypt",target]
    fb={k:v for (k,size),v in counts.items() if size==target and k in
        ("encrypt-transport-fallback","encrypt-busy-fallback","shape-fallback")}
    require(success==ev["successful_encrypt_full_size"] and sum(fb.values())==ev["full_size_fallbacks"],
            "inconsistent full responses")
    completed=ev["read_full_completions_in_window"]
    errors=any(k in ("missing-driver","auth-rejected") for k,_ in counts)
    if arm=="software" and not counts and completed and w["provider"]=="nettle_by_verified_process_configuration":
        cls="forced_software_verified"
    elif arm=="afalg" and success and fb:
        cls="mixed"
    elif (arm=="afalg" and success>=completed>0 and not fb and not errors
          and w["provider"]=="cesa_for_observed_full_size"):
        cls="confirmed_cesa_full_size"
    else:
        cls="unknown"
    return {"class":cls,"proof_scope":ev["proof_scope"],"scope":"whole connection counts versus window completions",
            "message_bytes":target,"full_window_completions":completed,"hardware_connection":success,
            "other_sizes":[op for op in ev["operations"] if op["bytes"]!=target],
            "fallback_by_cause":fb,"proof_sha256":ev["proof_reference"]}


def matched(w):
    t=w["cesa_trial"]
    worker=t["worker"]
    a,b=worker["first"],worker["last"]
    require(w["status"]=="success" and w["integrity"] is True and not w["censored"]
            and w["read_max_bytes"]==w["read_actual_bytes"]==122880
            and w["useful_ns"]==w["coverage_ns"]==60*10**9
            and t["schedule_met"] and t["completed_gets"]==len(t["actions"])==3
            and t["get_offsets_s"]==[2,22,42] and w["nfs_offer_Bps"]==8*MIB
            and w["nfs_bytes"]==w["nfs_verified_bytes"],"matched conditions")
    require(worker["same_tree_worker"] and a["clk_tck"]==b["clk_tck"]==100
            and worker["guaranteed_application_ns"]==w["useful_ns"]
            and a["reply_ns"]<=w["start_ns"]<w["start_ns"]+w["useful_ns"]<=b["send_ns"]
            and a["uptime_end_ns"]<b["uptime_ns"],"worker coverage")
    ticks={k:b[k]-a[k] for k in ("user","system","minflt","majflt")}
    ns=(ticks["user"]+ticks["system"])*10_000_000
    require(min(ticks.values())>=0 and ns==worker["worker_cpu_ns"]==w["worker_cpu_ns"],"worker ticks")
    for get,offset in zip(t["actions"],t["get_offsets_s"],strict=True):
        require(get["decision"]=="submit" and get["digest_match"] and get["local_bytes"]==16*MIB
                and get["planned_ns"]==w["start_ns"]+offset*10**9
                and 0<=get["flushed_ns"]-get["planned_ns"]<=t["max_dispatch_delay_ns"],
                "incomplete scheduled GET")
    require(w["smb_bytes"]==w["smb_verified_bytes"]==t["smb_target_bytes"]==48*MIB,"SMB dose")
    ev=t["provider_evidence"]
    require(ev["read_full_completions_in_window"]==408,"full sizes")
    if t["arm"]=="afalg":
        data={op["bytes"]:op["count"] for op in ev["operations"]
              if op["event"]=="encrypt" and op["bytes"]>=32768}
        require(data=={122960:408,65616:3} and not any("fallback" in op["event"]
                and op["bytes"]>=32768 for op in ev["operations"]),"residual or fallback")
    return dict(user_ns=ticks["user"]*10_000_000,system_ns=ticks["system"]*10_000_000,
                worker_ms_per_SMB_MiB=ns/48e6,minor_faults=ticks["minflt"],major_faults=ticks["majflt"],
                rss_last_kib=b["rss_kib"],coverage=worker["scope"],
                active_get_ns=sum(get["get_duration_ns"] for get in t["actions"]),
                max_active_gap_us=max(get["max_active_sink_gap_us"] for get in t["actions"]),
                guaranteed_application_ns=worker["guaranteed_application_ns"])


def diagnostic(w):
    t=w["cesa_trial"]
    report=t["aead"]
    system=t["system"]
    a,b=system["first"],system["last"]
    require(system["clk_tck"]==a["hz"]==b["hz"]==100 and
            system["nas_span_ms"]==b["uptime_ms"]-a["uptime_ms"] and
            system["nas_busy_ticks"]==sum(b["ticks"][i]-a["ticks"][i] for i in (0,1,2,5,6)),
            "system ticks")
    result=dict(enabled=t["observer_enabled"],nas_busy_ms=10*system["nas_busy_ticks"],
                nas_span_ms=system["nas_span_ms"],client_wall_ns=t["client_wall_ns"])
    if not t["observer_enabled"]:
        require(report is None,"observer disabled")
        return result
    records=report["records"]
    data=[x for x in records if x["message_bytes"] in (122960,65616)]
    require(len(records)-len(data)==report["excluded_controls"] and
            all(x["rc"]==0 and x["start_ns"]<=x["end_ns"] for x in data),"AEAD samples")
    for group,size,count in (("combined",None,137),("full",122960,136),("residue",65616,1)):
        subset=[x for x in data if not size or x["message_bytes"]==size]
        totals=report[group]
        require(len(subset)==count==totals["calls"] and
                sum(x["message_bytes"] for x in subset)==totals["message_bytes"] and
                sum(x["thread_cpu_ns"] for x in subset)==totals["thread_cpu_ns"] and
                sum(x["end_ns"]-x["start_ns"] for x in subset)==totals["wall_ns"],"AEAD totals")
    require(w["smb_bytes"]==w["smb_verified_bytes"]==16*MIB and w["integrity"],"GET coverage")
    result.update(thread_ms_per_SMB_MiB=report["combined"]["thread_cpu_ns"]/16e6,
                  controls=report["excluded_controls"],full=report["full"],residue=report["residue"])
    return result


def production(records):
    inputs=defaultdict(dict)
    diag=[]
    for r in records:
        if "matched" in r:
            arm="software" if r["arm"]=="software" else "hardware"
            inputs[r["pair_id"]][arm]=dict(worker_cpu_ns=r["worker_cpu_ns"],smb_bytes=r["smb_bytes"],
                duration_ns=r["useful_ns"],active_get_ns=r["matched"]["active_get_ns"],run_id=r["run_id"])
        if "diagnostic" in r and r["diagnostic"]["enabled"]:
            diag.append(dict(run_id=r["run_id"],arm=r["arm"],**r["diagnostic"]))
    return dict(source_kind="physical",provenance=REVISION,pairs=[dict(pair_id=k,**v)
                for k,v in sorted(inputs.items())],diagnostic=diag)


def measure(w,proofs):
    trial=w["cesa_trial"]
    x={k:w[k] for k in ("session_id","run_id","window_id","pair_id","replica","status","stop_reason",
       "read_max_bytes","read_actual_bytes","nfs_offer_Bps","useful_ns","coverage_ns","integrity",
       "cpu_ns","softirq_ns","worker_cpu_ns","smb_bytes","nfs_bytes","smb_max_pause_ns","provider")}
    x.update(arm=trial["arm"],mode=trial["mode"],evidence=evidence(w,proofs),
             children=children(trial.get("worker")),irq37=(w["irq"] or {}).get("37"),
             counter_start_ns=w["counter_start_ns"],counter_end_ns=w["counter_end_ns"],
             comparison=trial.get("comparison"),verified_smb=w.get("smb_verified_bytes"),
             verified_nfs=w.get("nfs_verified_bytes"),read_trace=trial.get("read_observation"))
    eligible=(trial["mode"]=="timed" and w["status"]=="success" and w["integrity"] is True
              and w["coverage_ns"]==w["useful_ns"] and (w["useful_ns"] or 0)>0)
    for service in ("smb","nfs"):
        size=w[service+"_bytes"]
        x[service+"_MiB_s"]=size*1e9/w["useful_ns"]/MIB if eligible and size is not None else None
    if trial["mode"]=="scheduled_gets":
        x["matched"]=matched(w)
    if trial["mode"]=="aead_diagnostic":
        x["diagnostic"]=diagnostic(w)
    span=(w["counter_end_ns"]-w["counter_start_ns"]) if None not in (
        w["counter_end_ns"],w["counter_start_ns"]) else None
    x.update(start_ns=w["start_ns"],end_ns=w["end_ns"],counter_busy_ns=w.get("counter_busy_ns"),
             censored=w["censored"],system_busy_pct=100*w["cpu_ns"]/span if span and w["cpu_ns"] is not None else None,
             irq37_s=x["irq37"]*1e9/span if span and x["irq37"] is not None else None)
    if w.get("before") and w.get("after"):
        a,b=w["before"],w["after"]
        ticks=[y-x for x,y in zip(a["cpu_ticks"],b["cpu_ticks"],strict=True)]
        busy=sum(ticks[i] for i in (0,1,2,5,6))
        require(a["clk_tck"]==b["clk_tck"]==100 and busy*10**7==w["counter_busy_ns"],"system ticks")
        require(b["irq"]["37"]-a["irq"]["37"]==x["irq37"],"CESA vector")
        x["system_pct_by_ticks"]=100*busy/sum(ticks[:8]) if sum(ticks[:8])>0 else None
    x["missing_reason"]={key:w["missing_reason"].get(key[1:],"unavailable, partial or outside measurement scope")
                         for key in missing(x)}
    return x


def pairs(rows):
    groups=defaultdict(dict)
    for x in rows:
        if x["mode"] not in ("timed","scheduled_gets") or x["read_max_bytes"]!=122880:
            continue
        key=(x["session_id"],x["pair_id"],x["replica"],x["nfs_offer_Bps"])
        require(x["arm"] not in groups[key],"duplicate arm")
        groups[key][x["arm"]]=x
    for (session,pair,replica,offer),arms in groups.items():
        valid=(set(arms)=={"software","afalg"} and
               all(x["smb_MiB_s"] is not None and x["read_actual_bytes"]==122880 for x in arms.values())
               and arms["software"]["evidence"]["class"]=="forced_software_verified"
               and arms["afalg"]["evidence"]["class"]=="confirmed_cesa_full_size")
        if all(x["mode"]=="scheduled_gets" for x in arms.values()):
            require(set(arms)=={"software","afalg"},"missing fixed-work arm")
            a,b=(arms[k] for k in ("software","afalg"))
            require(a["evidence"]["class"]=="forced_software_verified"
                    and b["evidence"]["class"]=="confirmed_cesa_full_size","provider attribution")
            yield dict(session=session,pair=pair,replica=replica,offer_Bps=offer,eligible=True,
                       mode="scheduled_gets",runs={k:v["run_id"] for k,v in arms.items()},
                       worker_saved_pct=100*(1-b["worker_cpu_ns"]/a["worker_cpu_ns"]),
                       nfs_delta_MiB=(b["nfs_bytes"]-a["nfs_bytes"])/MIB,
                       system_delta_pp=b["system_busy_pct"]-a["system_busy_pct"],
                       ticks_delta_pp=b["system_pct_by_ticks"]-a["system_pct_by_ticks"])
            continue
        result=dict(mode="timed",session=session,pair=pair,replica=replica,offer_Bps=offer,
                    runs={k:v["run_id"] for k,v in arms.items()},eligible=valid)
        if valid:
            for field in ("smb_MiB_s","nfs_MiB_s","smb_max_pause_ns","irq37_s","system_busy_pct"):
                a,b=(arms[k][field] for k in ("software","afalg"))
                result[field+"_delta"]=b-a if None not in (a,b) else None
        else:
            result["excluded"]="missing arm, failed transfer or incomplete attribution"
        yield result


def generate(dest):
    proofs={}
    batches=[]
    records=[]
    seen=set()
    for batch,pin in PINS.items():
        summary,m,rows=read(REVISION,batch,ROOT)
        require(summary["manifest_sha256"]==pin and m["extension"]=="cesa-trial-1"
                and m["source_kind"]=="physical" and m["fit_allowed"] is False,"source")
        if batch!=PREFLIGHT:
            require(m["preflight_manifest_sha256"]==PINS[PREFLIGHT],"wrong preflight")
        for index,w in enumerate(rows,1):
            require(ref(w) not in seen,"reused window")
            seen.add(ref(w))
            records.append(dict(batch=batch,record=index,**measure(w,proofs)))
        batches.append(dict(path=BASE+"/"+batch,manifest_sha256=pin,samba_git=m["samba_sha"],
                            build=m["build_sha"],dtb=m["dtb_sha"],clock=m["clock"],files=m["file_hashes"],
                            tcp_unknown=summary["tcp_unknown_or_replaced"],counts=summary["counts"]))
    dest.mkdir(parents=True,exist_ok=False)
    paired=list(pairs(records))
    report=dict(schema="k6-provider-v1",revision=REVISION,libraries=references(),batches=batches,fit_allowed=False,
                accepted=len(records),duplicates=0,rejected=0,status=Counter(w["status"] for w in records),
                missing=Counter(k for w in records for k in w["missing_reason"]),
                attribution=Counter(w["evidence"]["class"] for w in records),
                code=code_id("provider.py","migrate.py","freeze.py"),pairs=paired,
                windows=stream(dest/"windows.jsonl",records))
    report["production_sha256"]=write(dest/"production.json",production(records))
    write(dest/"manifest.json",report)
    return report


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dest",type=Path)
    result=generate(cli.parse_args().dest)
    print(result["status"],result["attribution"])
