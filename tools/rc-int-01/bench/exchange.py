"""Pack *already reduced and anonymized* closed blocks only. Never read credentials."""
import argparse
import json
from pathlib import Path
import re
from matrix import P, C, HERE, encode, sha, schedule, need, is_common, metrics
from offline import optional, uint, NS, TCP, delta, counters

# Additive to 138d4fc:tools/smb-datapath/qualification-8m/exchange.py.
FIELDS = ("start_ns end_ns useful_ns coverage_ns counter_start_ns counter_end_ns counter_first_span_ns "
          "counter_last_span_ns cpu_ns idle_ns softirq_ns worker_cpu_ns worker cache_before cache_after "
          "first_read_ns max_read_gap_ns smb_max_pause_ns response_production_ns "
          "gnutls_thread_cpu_ns explicit_copy_bytes scratch_peak_bytes irq polls dashboard_count "
          "dashboard_p95_ns dashboard_errors negotiated_read_bytes read_actual_bytes provider "
          "tx_message_bytes_histogram cesa_ops fallback_ops").split()
EXTRA = ("status integrity md_state smb_bytes smb_verified_bytes smb_post_cutoff_bytes nfs_bytes "
         "nfs_verified_bytes read_max_bytes provider_requested provider_evidence fallback_data_bytes "
         "accelerated_bytes clients_detail rx_bytes tx_bytes before after worker_peak_rss_kib "
         "worker_peak_pss_kib minor_faults major_faults memavail_min_kib pressure cache_matched "
         "counter_busy_ns eth_delta eth_irq eth_span_ns rx_discard loss iowait_ns cpu_ns_per_rx_frame "
         "cpu_ns_per_rx_mib cpu_ns_per_tx_mib tx_frames_per_s refill_success refill_failed rx_descriptors "
         "dashboard dashboard_p99_ns dashboard_max_ns stop_reason guard_causes "
         "digest_expected digest_observed source_row_sha256 storage irq_per_rx_mib irq_per_tx_mib phase_receipt_sha256").split()
IDS = ["session_id","run_id","window_id"]
CONFIG = IDS+["step","pair_id","load","phase","stack","image","stack_order","order","replicate",
              "mode","probes","direction","nfs_offer_Bps"]
STOPS = ("interrupted","timeout","no_progress","integrity_error","telemetry_loss","guard_stop")
HEX = r"[0-9a-f]{64}"


def timeseries(samples, start, end):
    selected = [s for s in samples if start<=s["start_ns"]<end]
    valid = sorted(s["latency_ns"] for s in selected if s["latency_ns"] is not None)
    need(all(map(uint,valid)), "dashboard latency")
    def rank(p):
        return valid[(p*len(valid)+99)//100-1] if valid else None
    return dict(dashboard=selected,dashboard_count=len(valid),dashboard_errors=len(selected)-len(valid),
                dashboard_p95_ns=rank(95),dashboard_p99_ns=rank(99),dashboard_max_ns=rank(100))


def combine_clients(clients, count, start, end):
    need(len(clients)==count and set(clients)=={f"smb{i+1}" for i in range(count)}, "clients")
    starts = [c["start_ns"] for c in clients.values()]
    need(min(starts)>=start and max(starts)<end and max(starts)-min(starts)<=
         P["conditions"]["max_dual_launch_skew_ms"]*10**6, "launch skew")
    for item in clients.values():
        n = item["smb_bytes"]
        points = item["smb_progress"]
        dt = end-item["start_ns"]
        need(item["cutoff_ns"]==end and item["status"]=="bench_cutoff" and item["integrity"] is True
             and uint(n) and n>0 and item["smb_verified_bytes"]==n and uint(item["smb_post_cutoff_bytes"])
             and re.fullmatch(HEX,item["digest_expected"]) and item["digest_expected"]==item["digest_observed"]
             and re.fullmatch(HEX,item["local_sha256"]) and item["local_sha256"]==item["local_expected_sha256"],
             "client prefix")
        need(points and points[-1][1]==n and points[-1][0]<=dt, "prefix progress")
        intervals = list(zip([[0,0]]+points,points))
        need(all(uint(t) and t>=u and uint(b) and b>a for (u,a),(t,b) in intervals),"file series")
        gaps = [b[0]-a[0] for a,b in intervals]+[dt-points[-1][0]]
        need(item["smb_max_pause_ns"]==max(gaps) and item["smb_first_progress_ns"]==gaps[0]
             and item["terminal_ns"]==gaps[-1] and item["between_progress_ns"]==max(gaps[1:-1],default=None),
             "file gaps")
    # Earliest service is not the slowest client. Keep all individual timings.
    return dict(clients_detail=clients,integrity=True,
                smb_max_pause_ns=max(c["smb_max_pause_ns"] for c in clients.values()),
                **{k:sum(c[k] for c in clients.values()) for k in
                   ("smb_bytes","smb_verified_bytes","smb_post_cutoff_bytes")})


def record(spec,item):
    need(item.keys()<=set(EXTRA+FIELDS+IDS) and all(spec[k]==item[k] for k in IDS),
         "unknown field or wrong order")
    need(re.fullmatch(HEX,item["source_row_sha256"]), "source")
    row = {k:spec[k] for k in CONFIG}
    row.update({k:item.get(k) for k in FIELDS+EXTRA})
    row["review_scope"] = "contrast" if spec["phase"] in ("AA","F1","F2") else "index_only"
    success = row["status"]=="success"
    need(success or row["status"] in STOPS, "status")
    if row["probes"]=="off":
        need(all(row[k] is None for k in ("polls","provider","refill_success","refill_failed",
            "rx_descriptors","cesa_ops","fallback_ops","first_read_ns","max_read_gap_ns",
            "read_actual_bytes","fallback_data_bytes","accelerated_bytes")), "attribution while OFF")
    if success:
        need(row["integrity"] is True and row["md_state"]==spec["md_expected"]
             and row["guard_causes"]==[] and not row["stop_reason"], "failed success")
        if row["review_scope"]=="index_only":
            need(isinstance(row["phase_receipt_sha256"],str) and
                 re.fullmatch(HEX,row["phase_receipt_sha256"]) and
                 row["phase_receipt_sha256"]!=row["source_row_sha256"],"missing independent phase receipt")
        else:
            a,b = row["start_ns"],row["end_ns"]
            need(uint(a) and uint(b) and a<b and row["loss"]==[] and row["cache_matched"] is True,
                 "window admission")
            duration = spec["window_s"]*NS if spec["window_s"] else b-a
            need(b-a>=duration and row["useful_ns"]==row["coverage_ns"]==duration, "coverage")
            row.update(timeseries(item["dashboard"],a,a+duration))
            period = NS*P["guard"]["dashboard_interval_s"]
            samples = [v["start_ns"] for v in row["dashboard"]]
            need(row["dashboard_count"]>=max(1,duration//period) and not row["dashboard_errors"]
                 and all(i<j for i,j in zip(samples,samples[1:]))
                 and max(j-i for i,j in zip([a]+samples,samples+[a+duration]))<=2*period,"dashboard coverage")
            if spec["mode"]=="timed":
                need(row["negotiated_read_bytes"]==row["read_max_bytes"]==P["stack"]["read_cap_bytes"],
                     "READ max")
                summary = combine_clients(item["clients_detail"],spec["clients"],a,a+duration)
                need(all(k not in item or item[k]==v for k,v in summary.items()),"client totals")
                row.update(summary)
            else:
                need(row["rx_bytes"]==spec["fixture_rx_B"] and row["tx_bytes"]==spec["fixture_tx_B"]
                     and re.fullmatch(HEX,row["digest_expected"])
                     and row["digest_expected"]==row["digest_observed"], "fixed work")
            need(uint(row["nfs_bytes"]) and row["nfs_bytes"]==row["nfs_verified_bytes"]
                 and (row["nfs_bytes"]>0)==(spec["nfs_offer_Bps"] is not None), "NFS integrity")
            if spec["mode"]=="timed":
                received,sent = 0,row["smb_bytes"]+row["nfs_bytes"]
            else:
                received,sent = row["rx_bytes"],row["tx_bytes"]
            need(isinstance(row["before"],dict) and isinstance(row["after"],dict),"missing endpoints")
            before,after = row["before"],row["after"]
            need(all(uint(p.get(k)) for p in (before,after)
                     for k in ("counter_send_ns","counter_reply_ns"))
                 and before["counter_reply_ns"]<=a and after["counter_send_ns"]>=a+duration,
                 "missing counter host coverage")
            recomputed = counters(before,after,received,sent)
            recomputed.pop("missing_reason")
            need(not recomputed["loss"] and recomputed["cpu_ns"] is not None
                 and row["before"]["eth_reply_ns"]<=a and row["after"]["eth_send_ns"]>=a+duration
                 and all(k not in item or item[k]==v for k,v in recomputed.items()),"loss or inconsistent counters")
            row.update(recomputed)
            need(all(uint(row[k]) for k in metrics(spec["load"]) if k!="elapsed_ns"),"missing metric")
    else:
        need(row["stop_reason"], "preserve stop reason")
    return optional(row,provider="off_or_unobserved",polls="off",refill_success="off",refill_failed="off",
                    rx_descriptors="off",first_read_ns="no_read_trace",max_read_gap_ns="no_read_trace",
                    nfs_offer_Bps="no_demand")


def build(closed):
    """No synthetic-to-physical conversion. Caller attests G2 and closure in a separate receipt."""
    kind = closed["source_kind"]
    need(kind in ("physical","synthetic") and closed["cleanup_verified"] is True,"closed block only")
    label = closed["session_id"]
    common = schedule("common")
    specs = [r for r in common if r["session_id"]==label]
    context = "common"
    if not specs:
        context = closed.get("selected")
        need(context in ("R0","ETH-H","R1"),"missing selection for branch")
        specs = [r for r in schedule(context) if not is_common(r) and r["session_id"]==label]
    need(specs and specs[0]["session_id"].startswith(C+"-"), "unknown session")
    batch = closed["batch_id"]
    need(re.fullmatch(re.escape(label)+r"-[0-9]{2}",batch), "batch namespace")
    need(re.fullmatch("[0-9a-f]{40}",closed["acquisition_sha"]), "runner SHA")
    refs = closed["source_sha256"]
    need({"plan","guard","build","controller","client","cleanup","runner","policy"}<=refs.keys()
         and all(re.fullmatch(HEX,x) for x in refs.values()), "receipt hashes")
    need(refs["guard"]==P["guard"]["ethernet_guard.py"] and refs["policy"]==sha((HERE/"policy.json").read_bytes())
         and refs["plan"]==sha(encode(schedule(context))), "method drift")
    if kind=="physical":
        need({"joint_review","g2_manifest","stack","return","raw_manifest"}<=refs.keys(), "physical receipts")
    need(closed.get("acquisition_id",batch)==batch,"acquisition namespace")
    if not batch.endswith("-01"):
        need("previous_manifest" in refs and refs["previous_manifest"]!=refs.get("raw_manifest"),
             "retry provenance")
    attempts = closed["windows"]
    need(0<len(attempts)<=len(specs), "attempt count")
    rows = [record(s,i) for s,i in zip(specs,attempts)]
    need(all(r["status"]=="success" for r in rows[:-1]) and
         (len(rows)==len(specs) or rows[-1]["status"]!="success"), "silent omission or continuation")
    need(len({r["source_row_sha256"] for r in rows})==len(rows),"source alias")
    ids = {tuple(r[k] for k in IDS) for r in rows}
    for row in rows:
        row["acquisition_id"] = batch
    tcp = [dict(flow,acquisition_id=batch) for flow in closed["tcp"]]
    need(all(flow.get("acquisition_id",batch)==batch for flow in closed["tcp"]), "mixed TCP acquisition")
    seen = set()
    for flow in tcp:
        key = tuple(flow[k] for k in IDS)
        alias = flow["flow_id"]
        need(key in ids and (key,alias) not in seen and flow["protocol"] in ("smb","nfs","ssh","tcp")
             and re.fullmatch(flow["protocol"]+"[12]",alias), "flow identity")
        seen.add((key,alias))
        if flow["continuous"] is True:
            need(flow["last_ns"]>flow["first_ns"] and flow["delta"]==delta(flow["before"],flow["after"],TCP),
                 "flow delta")
        else:
            need(flow["continuous"] is False and flow["delta"] is None
                 and flow["missing_reason"]["delta"],"ambiguous flow")
    for spec,row in zip(specs,rows):
        if row["status"]=="success" and spec["mode"]=="timed":
            key = tuple(row[k] for k in IDS)
            expected = {f"smb{i+1}" for i in range(spec["clients"])}
            if spec["nfs_offer_Bps"] is not None:
                expected.add("nfs1")
            need({a for k,a in seen if k==key}==expected,"socket coverage")
    files = {f"{name}.jsonl":b"".join(map(encode,items)) for name,items in (("windows",rows),("tcp",tcp))}
    m = dict(schema_version="sim06-smb-v1",extension="rc-int-01-v2",campaign_id=C,batch_id=batch,acquisition_id=batch,
        source_kind=kind,source_base=P["source_base"],source_sha256=refs,build_sha=refs["build"],
        acquisition_sha=closed["acquisition_sha"],config=dict(P["stack"],config_id=specs[0]["image"]),
        clock=dict(app="client-monotonic",counter="nas-uptime",worker="nas-monotonic",tcp="nas-monotonic"),
        units=dict(time="ns",bytes="B",rss="KiB",tcp_retrans="segments",irq="count",frames="frames"),
        fit_allowed=False,timing_eligible=False,plan_revision=2,plan_scope=context,
        review_scope=rows[0]["review_scope"],planned_windows=len(specs),records=len(rows),
        not_started=[r["run_id"] for r in specs[len(rows):]],clock_alignment=None,
        missing_reason={"clock_alignment":"not_calibrated"},file_hashes={k:sha(v) for k,v in files.items()})
    files["manifest.json"] = encode(m)
    # Index once, never list as a second observation or feed the historical fit.
    index = dict(schema="qk-cal-v1",source_kind=kind,op="index",
                 data=dict(contract="sim06-smb-v1",manifest=sha(files["manifest.json"]),
                           reason="no_paired_forecast"))
    return files,index


def unique(items):
    d = dict(items)
    need(len(d)==len(items), "duplicate input field")
    return d


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("closed",type=Path)
    cli.add_argument("output",type=Path)
    a = cli.parse_args()
    files,index = build(json.loads(a.closed.read_bytes(),object_pairs_hook=unique))
    dest = a.output
    dest.mkdir(parents=True,exist_ok=False)
    for name,data in files.items():
        (dest/name).write_bytes(data)
    print(encode(index).decode(),end="")
