# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild standalone SIM-06 batches from the public SMB reductions only."""
import argparse
from collections import Counter
import hashlib
import json
import re
import sys
import observed as observer
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "docs/evidence/v1.91-rc1/smb-server-data/k6-8m"
KERNEL = "7c25219c0186714a822db6d9b274cd7888ac63595f4d834e90472f2fcb5678e9"
BASE = "9131d2989d3b01e17fb86486ccf0ddc3f273c942"
MIB = 1 << 20
PLAN = [("software", 120), ("afalg", 120), ("afalg", 128), ("afalg", 8192), ("software", 8192)]
DIAG = "p0-diagnostic-01"
OBSERVED = "p2-copy-observed-01"
CONFIG = dict(config_id="r4-c2-c0", rx_usec=250, tx_usec=0, mmio_snapshots=False,
              dialect="3.1.1", cipher="AES-128-CCM", signing_required=True)
CLOCK = dict(app="client-monotonic", counter="nas-uptime", worker="nas-uptime")
FIELDS = ("start_ns end_ns useful_ns coverage_ns counter_start_ns counter_end_ns counter_first_span_ns "
          "counter_last_span_ns cpu_ns idle_ns softirq_ns worker_cpu_ns worker cache_before cache_after "
          "first_read_ns max_read_gap_ns smb_max_pause_ns response_production_ns "
          "gnutls_thread_cpu_ns explicit_copy_bytes scratch_peak_bytes irq polls dashboard_count "
          "dashboard_p95_ns dashboard_errors negotiated_read_bytes read_actual_bytes provider "
          "tx_message_bytes_histogram cesa_ops fallback_ops").split()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def unique(items):
    result = dict(items)
    require(len(items) == len(result), "duplicate key")
    return result


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique)


def uint(n):
    return type(n) is int and n >= 0


def complete(row):
    missing = row.setdefault("missing_reason", {})
    for key in FIELDS:
        if row.setdefault(key, None) is None:
            missing.setdefault(key, "not_recorded")
    require(set(missing) == {k for k, v in row.items() if v is None}, "missingness")
    return row


def geometry(cap):
    full, residue = divmod(16*MIB, cap)
    hist = {str(cap + 80): full}
    if residue:
        hist[str(residue+80)] = 1
    return hist


def diag_rows(data):
    require(data["profile"] == "p0-provider" and data["kernel_notes_sha256"] == KERNEL
            and len(data["rows"]) == len(PLAN), "campaign plan")
    rows = []
    for i, (arm, kib) in enumerate(PLAN, 1):
        case = data["rows"][i-1]
        w, p = case["wire"], case["proof"]
        cap = kib*1024
        require(case["sequence"] == i and p["arm"] == arm and p["read_cap_bytes"] == w["read_cap_bytes"] == cap
                and p["synthetic"] is False and all(p[k] is True for k in
                ("isolated", "env_verified", "binary_verified", "wire_matches"))
                and w["direction"] == "nas-to-client" and w["single_read_geometry_matches"]
                and w["transform_overhead_bytes"] == 52 and w["verified_bytes"] == p["verified_bytes"] == 16*MIB,
                "GET proof")
        hist = geometry(cap)
        inbound, controls = w["client_message_bytes_histogram"], w["server_control_bytes_histogram"]
        require(w["message_bytes_histogram"] == hist and inbound and controls and
                not set(hist).intersection(set(inbound) | set(controls)), "ambiguous geometry")
        n = sum(hist.values())
        hw = arm == "afalg" and cap == 122880
        expected = Counter()
        if arm == "afalg":
            for event, histogram in [("decrypt", inbound), ("encrypt", controls),
                                     ("encrypt" if hw else "shape-fallback", hist)]:
                expected.update({(event, int(size)): count for size, count in histogram.items()})
        observed = Counter()
        for event in p["events"]:
            observed[event["event"], event["message_bytes"]] += event["events"]
        require(expected == observed, "provider events")
        provider = "cesa" if hw else "nettle"
        require(p["provider_actual"] == provider and p["cesa_ops"] == (n if hw else 0)
                and p["fallback_ops"] == (n if arm == "afalg" and not hw else 0), "provider count")
        rows.append(complete(dict(session_id="smb8-diag-01", run_id=f"d{i}", window_id="w1",
                pair_id="d120" if i <= 2 else ("d8192" if i >= 4 else "d128"),
                status="success", integrity=True, md_state="idle", nfs_bytes=0,
                nfs_offer_Bps=0, smb_bytes=16*MIB, smb_verified_bytes=16*MIB, read_max_bytes=cap,
                provider_requested=arm, provider=provider, tx_message_bytes_histogram=hist,
                provider_evidence="trace_and_wire" if arm == "afalg" else "binary_and_selector",
                cesa_ops=p["cesa_ops"], fallback_ops=p["fallback_ops"], source_row_sha256=sha(encode(case)))))
    return rows

def check_private_diagnostic(folder):
    public = read(DATA/"p0-provider.json")["rows"]
    require(read(folder/"cleanup.json")["verified"], "diagnostic cleanup")
    for item in public:
        case = folder/f"case-{item['sequence']:02d}"
        require(read(case/"proof.json") == {"proof":item["proof"], "wire":item["wire"]}, "private receipt")
        require(read(case/"negotiate.json")["negotiated_read_write_trans"][0] ==
                item["proof"]["read_cap_bytes"], "diagnostic negotiation")
        observed = Counter((case/"trace.txt").read_bytes().splitlines(keepends=True))
        expected = Counter({f"{x['event']} {x['message_bytes']}\n".encode():x["events"]
                            for x in item["proof"]["events"]})
        require(observed == expected, "private trace")


def diagnostic():
    source = (DATA/"p0-provider.json").read_bytes()
    return diag_rows(decode(source)), {"p0_provider": sha(source)}, []


def ns(t):
    return round(t * 10**9)


def read(path):
    return decode(path.read_bytes())


def take(values, names):
    result = {k: values[k] for k in names.split()}
    require(all(map(uint, result.values())), "negative or absent measurement")
    return result


def cache(source):
    return {name: take(source[name+"-data"], "pages resident page_bytes")
            for name in ("smb", "nfs") if name+"-data" in source}


PORT = ("irq c0_napi_polls good_frames_sent rx_overrun rx_discard rx_dropped tx_dropped "
        "rx_errors tx_errors c0_irq_snapshots c0_rx_refill_failed")


def snapshot(data, event):
    require(data["sync_action"] == "idle" and data["coherent"] and not data["degraded"]
            and not data["ext4_errors"] and data["clk_tck"] == 100, "storage or clock")
    port = take(data["port_eth0"], PORT)
    require(port["irq"] == event["irq"] and not port["c0_irq_snapshots"], "Ethernet endpoint")
    return dict(uptime_ns=ns(data["uptime"]), uptime_end_ns=ns(data["uptime_end"]),
                cpu_ticks=data["cpu"][:8], clk_tck=data["clk_tck"],
                irq=take(data["irq"], "storage eth cesa"), mem_available_kib=data["mem_available_kib"],
                ethernet=port, eth_uptime_ns=event["nas_uptime_cs"]*10**7,
                eth_send_ns=ns(event["host_send_s"]), eth_reply_ns=ns(event["client_s"]))


def counters(a, b):
    for point in (a, b):
        require(len(point["cpu_ticks"]) == 8 and all(map(uint, point["cpu_ticks"]))
                and point["clk_tck"] == 100 and point["uptime_ns"] <= point["uptime_end_ns"]
                and point["eth_send_ns"] <= point["eth_reply_ns"], "endpoint")
    tick = [y-x for x, y in zip(a["cpu_ticks"], b["cpu_ticks"], strict=True)]
    require(min(tick) >= 0 and sum(tick) > 0, "system tick regression")
    start, end = [(v["uptime_ns"]+v["uptime_end_ns"])//2 for v in (a, b)]
    require(start < end and a["eth_uptime_ns"] < b["eth_uptime_ns"], "counter order")
    busy = sum(tick[i] for i in [0, 1, 2, 5, 6])*10**7
    irq = {k: b["irq"][k]-a["irq"][k] for k in ("storage", "eth", "cesa")}
    eth = {k: b["ethernet"][k]-a["ethernet"][k] for k in PORT.split()}
    require(min(irq.values()) >= 0 and min(eth.values()) >= 0, "IRQ or port regression")
    return dict(counter_busy_ns=busy, cpu_ns=busy if busy <= end-start else None,
                idle_ns=tick[3]*10**7, softirq_ns=tick[6]*10**7, counter_start_ns=start, counter_end_ns=end,
                counter_first_span_ns=a["uptime_end_ns"]-a["uptime_ns"],
                counter_last_span_ns=b["uptime_end_ns"]-b["uptime_ns"],
                irq=irq, polls=eth["c0_napi_polls"], eth_delta=eth)


TCP = "bytes_sent bytes_acked bytes_received bytes_retrans total_retrans"


def flows(case, ids):
    source = read(case/"tcp-1.json")
    records = []
    for protocol in ("smb", "nfs"):
        service = source["services"].get(protocol)
        if not service or (protocol == "nfs" and not any(r.get("nfs") and r["nfs"].get("sockets") for r in source["points"])):
            continue
        a, b = [v[protocol] for v in source["points"]]
        first, last = a["sockets"], b["sockets"]
        span = b["nas_us"]-a["nas_us"]
        row = dict(ids, protocol=protocol, flow_id=protocol+"1", first_ns=a["nas_us"]*1000,
                   last_ns=b["nas_us"]*1000, continuous=False, before=None, after=None,
                   delta=None, missing_reason={k:"no_unique_pair" for k in ("before","after","delta")})
        if len(first) == 1 and first.keys() == last.keys() and service["status"] == "single_pair":
            key = next(iter(first))
            x, y = take(first[key], TCP), take(last[key], TCP)
            delta = {k:y[k]-x[k] for k in x}
            require(min(delta.values()) >= 0 and service["deltas"][key] == delta
                    and service["elapsed_us"] == span and span > 0, "TCP mismatch")
            row.update(continuous=True, before=x, after=y, delta=delta, missing_reason={})
        records.append(row)
    return records


def dashboard(case, start, end):
    selected = [s for s in read(case/"telemetry-1.json") if start <= ns(s["start_s"]) < end]
    return [dict(start_ns=ns(s["start_s"]), latency_ns=round(s["ms"]*10**6) if s.get("ms") is not None
                 and not s.get("error") else None) for s in selected]


def percentiles(samples):
    times = sorted(s["latency_ns"] for s in samples if s["latency_ns"] is not None)
    count = len(times)
    return dict(dashboard_count=count, dashboard_errors=len(samples)-count,
                dashboard_p95_ns=times[(95*count+99)//100-1] if count else None)


def observed(case, ids):
    phase, = [decode(s) for s in (case/"phases.jsonl").read_bytes().splitlines()]
    require(phase["stage"] == "closed" and phase["status"] == "observed", "incomplete phase")
    events = [decode(s) for s in (case/"events.jsonl").read_bytes().splitlines()]
    bounds = [e for e in events if e["marker"] == "ethernet-endpoint"]
    require(len(bounds) == 2, "Ethernet coverage")
    a, b = [snapshot(phase[name], item) for name, item in zip(["before", "after"], bounds)]
    start, end = ns(phase["start"]), ns(phase["end"])
    useful = min(end-start, phase["seconds"]*10**9)
    samples = dashboard(case, start, start+useful)
    result = dict(ids, start_ns=start, end_ns=end, useful_ns=useful, coverage_ns=useful,
                  dashboard=samples, before=a, after=b, cache_before=cache(phase["cache_before"]),
                  cache_after=cache(phase["cache_after"]), smb_bytes=phase["smb_bytes"],
                  nfs_bytes=phase["nfs_bytes"], md_state="idle", **counters(a,b), **percentiles(samples))
    if result["cpu_ns"] is None:
        result["missing_reason"] = {"cpu_ns":"ticks_exceed_interval"}
    return result, phase


def progress_stats(progress, duration):
    points = [[0, 0]] + progress
    require(all(x[0] <= y[0] and x[1] < y[1] for x,y in zip(points, progress))
            and points[-1][0] <= duration, "progress")
    gaps = [b[0]-a[0] for a,b in zip(points, progress)]
    return dict(smb_max_pause_ns=max([duration-points[-1][0]]+gaps),
                smb_first_progress_ns=gaps[0] if gaps else None)



def interrupted(case, row, planned, filename="attempt.json"):
    attempt = read(case/filename)
    require(attempt["status"] == "interrupted", "missing interruption record")
    exc = attempt.get("exception")
    if exc not in ("ValueError", "OSError", "RuntimeError", "TimeoutError", "CalledProcessError",
                   "TimeoutExpired", "BrokenPipeError", "KeyboardInterrupt", "AssertionError"):
        exc = "other"
    row.update(status="interrupted", stop_reason="case_incomplete", exception_class=exc,
               planned_windows=planned, attempt_sha256=sha((case/filename).read_bytes()),
               smb_bytes=None, integrity=None, smb_verified_bytes=None)
    if (case/"phases.jsonl").exists():
        phase, = [decode(s) for s in (case/"phases.jsonl").read_bytes().splitlines()]
        require(phase["stage"] in ("preflight", "endpoint_before", "clients", "endpoint_after",
                                   "validation", "cache_after", "closed"), "phase stage")
        row.update(stop_stage=phase["stage"], nfs_bytes=phase.get("nfs_bytes"),
                   nfs_verified=phase.get("nfs", {}).get("verified"),
                   start_ns=ns(phase["start"]) if "start" in phase else None,
                   end_ns=ns(phase["end"]) if "end" in phase else None)
        if row["nfs_bytes"] is not None:
            require(uint(row["nfs_bytes"]), "partial NFS")
        require(row["nfs_verified"] is None or type(row["nfs_verified"]) is bool, "NFS verification")
    for key in ("client_start_ns", "client_end_ns"):
        if attempt.get(key) is not None:
            require(uint(attempt[key]), "attempt time")
            row[key] = attempt[key]
    row["missing_reason"] = {k:"interrupted" for k,v in row.items() if v is None}
    return complete(row)



def timed_case(case, session, plan):
    c = read(case/"case.json")
    i = c["sequence"]
    cap, offer, arm = c["read_max_bytes"], c["nfs_offer"], c["provider_arm"]
    require(c["kernel_notes_sha256"] == KERNEL and c["rx_usec"] == 250 and c["tx_usec"] == 0
            and arm in ("software", "afalg") and cap in (122880, 8388608)
            and offer in (None, 0, 8) and c["seconds"] == 60 and c.get("tx") in (None, "stock", "stream32")
            and c["stage"] in ("opening", "closing", "comparison", "copies"), "configuration")
    probe = "client READ trace and worker samples; provider trace disabled" if session == OBSERVED else "provider and READ trace disabled"
    require(c["probe"] == probe, "unexpected instrumentation")
    require((cap, offer, arm, c["stage"], c["pair"], c.get("tx")) ==
            (plan["cap"], plan["offer"], plan["provider"], plan["stage"], plan["pair"], plan.get("tx")),
            "case plan")
    ids = dict(session_id=session, run_id=f"r{i}", window_id="w1")
    require(c["pair"] is None or uint(c["pair"]), "pair")
    pair = str(c["pair"]) if c["pair"] else c["stage"]
    result, phase = observed(case, ids)
    neg, sess = read(case/"negotiate.json"), read(case/"session.json")
    require(neg["negotiated_read_write_trans"][0] == cap and neg["dialect"] == "3.1.1"
            and neg["server_requires_signing"] and sess["ccm128"] == sess["cmac"] == 1, "SMB configuration")
    s = phase["smb"]
    require((s["digest_match"] is True or (s["digest_match"] is None and not s["local_bytes"]))
            and s["delivered_bytes"] == phase["smb_bytes"] <= s["local_bytes"]
            and s["status"] in ("bench_cutoff", "complete", "timeout", "protocol_timeout"), "SMB outcome")
    if offer is not None:
        require(phase["nfs"]["verified"] and phase["nfs"]["delivered_bytes"] == phase["nfs_bytes"], "NFS bytes")

    progress = [[ns(t), n] for t,n in s["progress"]]
    require((progress[-1][1] if progress else 0) == phase["smb_bytes"], "progress coverage")
    result.update(progress_stats(progress, ns(s["duration_s"])))
    status = "success" if progress else "no_progress"
    if s["status"] in ("timeout","protocol_timeout"):
        status = "timeout"
    result.update(pair_id=f"{session}-{pair}", status=status,
                  smb_status=s["status"], smb_progress=progress, smb_duration_ns=ns(s["duration_s"]),
                  smb_start_ns=ns(s["started_at"]), integrity=s["digest_match"], smb_verified_bytes=phase["smb_bytes"],
                  smb_post_cutoff_bytes=s["local_bytes"]-s["delivered_bytes"], stage=c["stage"],
                  nfs_offer_Bps=0 if offer is None else (offer*MIB if offer else None),
                  read_max_bytes=cap, negotiated_read_bytes=cap, tx_profile=c.get("tx","r4"),
                  provider_requested=arm, provider_evidence="separate_diagnostic")
    missing = result.setdefault("missing_reason", {})
    if not progress:
        missing["smb_first_progress_ns"] = "no_progress"
        if result["integrity"] is None:
            missing["integrity"] = "no_local_bytes"
    if offer == 0:
        missing["nfs_offer_Bps"] = "uncapped"
    for key in ("provider", "tx_message_bytes_histogram", "cesa_ops", "fallback_ops", "worker",
                "worker_cpu_ns", "first_read_ns", "max_read_gap_ns", "read_actual_bytes",
                "gnutls_thread_cpu_ns", "response_production_ns", "explicit_copy_bytes", "scratch_peak_bytes"):
        missing[key] = "probe_off"
    if session == OBSERVED:
        result.update(observer.reads(case, result))
        result["child_group"] = observer.children(case)
        for key in ("first_read_ns", "max_read_gap_ns", "read_actual_bytes"):
            if result[key] is not None:
                del missing[key]
            else:
                missing[key] = "insufficient_events"
        missing["worker_cpu_ns"] = missing["worker"] = "group_only"
    return complete(result), flows(case, ids)


def timed(folder, batch):
    run, cleanup = read(folder/"run.json"), read(folder/"cleanup.json")
    require(cleanup["verified"] is True and not (folder/"scope.private.json").exists(), "batch open")
    rows, tcp, sources = [], [], {}
    count = len(list(folder.glob("case-*")))
    require(0 < count <= len(run["plan"]), "extra or missing cases")
    for i, plan in enumerate(run["plan"][:count], 1):
        case = folder/f"case-{i:02d}"
        if (case/"attempt.json").exists():
            require(i == count and plan["provider"] in ("software","afalg"), "interrupted sequence")
            rows.append(interrupted(case, dict(session_id=batch, run_id=f"r{i}", window_id="w1",
                       pair_id=f"{batch}-{plan['pair'] or plan['stage']}", provider_requested=plan["provider"],
                       read_max_bytes=plan["cap"], tx_profile=plan.get("tx","r4")), len(run["plan"])))
            continue
        row, sockets = timed_case(case, batch, plan)
        require(row["run_id"] == f"r{i}", "case sequence")
        rows.append(row)
        tcp.extend(sockets)
        files = ["case.json", "phases.jsonl", "telemetry-1.json", "tcp-1.json", "events.jsonl"]
        if batch == OBSERVED:
            files.extend(["workers.jsonl", "worker-sampler.json", "read-timeline.csv", "read-summary.json"])
        for file in files:
            sources[f"r{i}-{file}"] = sha((case/file).read_bytes())

    for name in ("run.json","cleanup.json",batch[:2]+"-provenance.json"):
        sources[name] = sha((folder/name).read_bytes())
    proof = read(folder/(batch[:2]+"-provenance.json"))
    sources["runner"] = proof["runner"] if batch.startswith("p2") else proof["sha256"]["p0.py"]
    if batch.startswith("p2"):
        require(len(proof["proofs"])==2 and folder.name.startswith(batch[:-2]), "copy proof sources")
        sources.update(launcher=proof["copy_launcher"], tx=proof["tx_buffers"],
                       r1_proof=proof["proofs"][0], r2_proof=proof["proofs"][1])
        validate_copy_sources(sources)
    return rows, sources, tcp


TIMED = ("p0-reference-01", "p2-copy-limit-01", "p2-copy-solo-01", "p2-copy-free-01")


B1 = tuple("b1-"+stage+"-01" for stage in ("pilot", "historical", "idle", "shape", "fixed", "fresh", "geometry"))


PACE = tuple(f"pace-{step}s-{profile}-{pairs}pair-{n:02d}" for step in (2,4)
             for profile in ("basic","sites") for pairs in (1,2,3) for n in (1,2))


def audit_worker(row):
    w = row["worker"]
    require(row["cache_before"]["nfs"]["page_bytes"] == row["cache_after"]["nfs"]["page_bytes"]
            == w["page_bytes"] > 0, "page size")
    points = w["points"]
    require(w["worker_continuous"] is True and points[0]["reply_ns"] <= row["start_ns"]
            and points[-1]["send_ns"] >= row["start_ns"] + row["useful_ns"], "worker coverage")
    for a,b in zip(points, points[1:]):
        require(a["reply_ns"] < b["send_ns"] and a["uptime_end_ns"] <= b["uptime_ns"]
                and a["clk_tck"] == b["clk_tck"] == 100
                and all(a[k] <= b[k] for k in ("user","system","minflt","majflt")), "worker interval")
    deltas = {k:points[-1][k]-points[0][k] for k in ("user","system","minflt","majflt")}
    require(row["worker_cpu_ns"] == (deltas["user"]+deltas["system"])*10**7
            and w["minor"] == deltas["minflt"] and w["major"] == deltas["majflt"], "worker delta")
    gets = row["gets"]
    require(sum(g["local_bytes"] for g in gets) == row["smb_bytes"], "GET total")
    per_get = w.get("sample_after_get", True)
    require(type(per_get) is bool and (len(points) == 2 or per_get), "worker mode")
    for i, g in enumerate(gets):
        left, right = (points[i], points[i+1]) if per_get else (points[0], points[-1])
        require(left["reply_ns"] <= g["sent_ns"] < g["pull_end_ns"] <= right["send_ns"]
                and g["digest_match"] and g["first_read_ns"] == g["first_recv_ns"] - g["sent_ns"]
                and sum(int(k)*v for k,v in g["read_lengths"].items()) == g["local_bytes"], "GET")
    require(row["first_read_ns"] == (gets[0]["first_read_ns"] if gets else None), "first READ")



def audit_geometry(rows):
    # SHA-256 of the scoped zero-filled fixtures. Keys are sizes in MiB.
    digests = {4:"bb9f8df61474d25e71fa00722318cd387396ca1736605e1248821cc0de3d3af8",
               16:"080acf35a507ac9849cfcba47dc2ad83e01b75663a516279c8b9d243b719643e",
               48:"152ba99dbaf6c7dde5955a8484835194ed4fc0f20a0ea774667f148a25cb03c4"}
    require(len(rows) == 10 or (len(rows)<10 and rows[-1]["status"]=="interrupted"), "geometry coverage")
    for i, row in enumerate(rows):
        if row["status"]=="interrupted":
            require(i+1==len(rows) and row["planned_windows"]==10, "geometry interruption")
            break
        pair = i//2
        n,mib = [(1,48),(3,16),(3,4),(1,16),(12,4)][pair]
        arm = "afalg" if i%2 != pair%2 else "software"
        full, tail = divmod(mib*MIB,122880)
        require(len(row["gets"])==n and row["provider_requested"]==arm and row["nfs_offer_Bps"]==8*MIB
                and row["worker"]["sample_after_get"] is False and row["pair_id"]==f"{row['session_id']}-{pair+1}"
                and row["cesa_ops"] == (n*(full+1) if arm=="afalg" else 0), "geometry plan")
        for j,g in enumerate(row["gets"]):
            require(g["planned_ns"]==row["start_ns"]+(2+j*(60//n))*10**9 and g["slot"]==j+1
                    and g["sha256"]==digests[mib] and g["read_lengths"]=={"122880":full,str(tail):1},
                    "geometry READ")


def memory(folder, batch):
    sys.path.insert(0, str(HERE.parent/"memory-8m"))
    import reduce_b1
    program = read(folder/"b1-program.json")
    require(folder.name.startswith(batch[:-2]), "B1 folder")
    rows, tcp = [], []
    sources = {"runner":program["runner_sha256"], "program":sha((folder/"b1-program.json").read_bytes())}
    for item in reduce_b1.read_batch(folder):
        i = item["sequence"]
        case = folder/f"case-{i:02d}"
        ids = dict(session_id=batch, run_id=f"r{i}", window_id="w1")
        sources[f"reduction_{i}"] = sha(encode(dict(item, sample_after_get=item.get("sample_after_get", True))))
        if item["status"] == "interrupted":
            rows.append(interrupted(case, dict(ids, provider_requested=item["arm"],
                       pair_id=f"{batch}-{program['plan'][i-1]['replica']}"), len(program["plan"])))
            continue
        row, phase = observed(case, ids)
        settings = read(case/"case.json")
        require(settings["kernel_notes_sha256"] == KERNEL and settings["program"] == program["plan"][i-1]
                and item["verified_bytes"] == row["smb_bytes"] and item["nfs_verified_bytes"] == row["nfs_bytes"],
                "worker attribution")
        gets = item["gets"]
        worker = {k:item[k] for k in ("points","worker_continuous","segments","minor","major","close","page_bytes")}
        worker["sample_after_get"] = item.get("sample_after_get", True)
        row.update(pair_id=f"{batch}-{item['replica']}", status="success", smb_verified_bytes=item["verified_bytes"],
                   integrity=True, nfs_offer_Bps=8*MIB, read_max_bytes=122880, provider_requested=item["arm"],
                   provider=item["provider"], provider_evidence="worker_and_trace" if gets else "idle",
                   worker=worker, gets=gets, worker_cpu_ns=item["worker_cpu_ns"], first_read_ns=item["first_read_ns"],
                   negotiated_read_bytes=read(case/"negotiate.json")["negotiated_read_write_trans"][0])
        if gets:
            row.update(max_read_gap_ns=max(g["max_read_gap_ns"] for g in gets),
                       smb_max_pause_ns=max(g["max_contiguous_gap_ns"] for g in gets),
                       read_actual_bytes=max(int(k) for g in gets for k in g["read_lengths"]))
            hist = Counter()
            for g in gets:
                hist.update({int(length)+80: count for length, count in g["read_lengths"].items()})
            if item["arm"] == "afalg":
                trace = (case/"trace.txt").read_bytes()
                sources[f"trace_{i}"] = sha(trace)
                events = Counter(int(line.split()[1]) for line in trace.splitlines()
                                 if line.startswith(b"encrypt ") and int(line.split()[1]) >= 16384)
                require(events == hist, "READ and TX count")
                row.update(cesa_ops=sum(events.values()), fallback_ops=0,
                           tx_message_bytes_histogram={str(k):n for k,n in events.items()})
            else:
                row.update(cesa_ops=0, fallback_ops=0, provider_evidence="worker_configuration")
        else:
            missing = row.setdefault("missing_reason", {})
            for field in ("provider","first_read_ns","max_read_gap_ns","read_actual_bytes",
                          "smb_max_pause_ns","tx_message_bytes_histogram","cesa_ops","fallback_ops"):
                missing[field] = "idle"
        audit_worker(row)
        rows.append(complete(row))
        tcp.extend(flows(case, ids))
    return rows, sources, tcp


COPY_DIAG = "p2-diagnostic-01"


def validate_copy_sources(sources):
    diag = read(HERE/"sim06"/COPY_DIAG/"manifest.json")["source_sha256"]
    require(all(diag[k] == sources[k] for k in ("runner","launcher","tx","r1_proof","r2_proof")),
            "diagnostic and timed artifacts differ")


def copy_rows(folder):
    run = read(folder/"run.json")
    require(run["plan"] == ["stock", "stream32"] and read(folder/"cleanup.json")["verified"]
            and not (folder/"scope.private.json").exists(), "copy proof cleanup")
    require(run["tx_sha256"] == "c599541dccef6dc73c01e6239ce5703c5cdaae8af41ecdcc4acba45aa5b7f8bd",
            "copy DSO")
    sources = {"tx":run["tx_sha256"], "runner":run["runner_sha256"], "launcher":run["launcher_sha256"]}
    rows = []
    for i, mode in enumerate(run["plan"], 1):
        case = folder/f"case-{i:02d}"
        if (case/"attempt.json").exists():
            rows.append(interrupted(case, dict(session_id=COPY_DIAG, run_id=f"r{i}", window_id="w1",
                       pair_id="d-copy", provider_requested="software", tx_profile=mode), 2))
            break
        proof = read(case/"proof.json")
        raw = (case/"copies.csv").read_bytes()
        wire = proof["wire"]
        cap = 8*MIB
        hist = geometry(cap)
        require(proof["tx"] == mode and proof["route_verified"] and wire["verified_bytes"] == 16*MIB
                and wire["message_bytes_histogram"] == hist and wire["single_read_geometry_matches"]
                and wire["read_cap_bytes"] == cap, "copy proof")
        calls = []
        for line in raw.splitlines():
            route, *raw_fields = line.decode("ascii").split(",")
            fields = list(map(int, raw_fields))
            require(len(fields) == 15 and min(fields) >= 0 and not fields[2], "trace completeness")
            if fields[1] != cap+80:
                continue
            require(route == ("stream" if mode == "stream32" else "stock")
                    and fields[0] == (32768 if mode == "stream32" else 0), "copy selector")
            if mode == "stream32":
                require(fields[3:8] == [0,0,232,257,259], "copy metrics")
            calls.append(dict(nas_start_ns=fields[8], nas_elapsed_ns=sum(fields[9:12]),
                              thread_cpu_ns=sum(fields[12:15]), message_bytes=fields[1]))

        require(len(calls) == len(proof["records"]) == 2, "response count")
        for record, checked in zip(calls, proof["records"]):
            require(all(checked[k] == v for k,v in record.items()), "CPU or wall mismatch")
        start, end = proof["client_start_ns"], proof["client_end_ns"]
        row = dict(session_id=COPY_DIAG, run_id=f"r{i}", window_id="w1", pair_id="d-copy",
                   status="success", integrity=True, md_state="idle", nfs_bytes=0, nfs_offer_Bps=0,
                   smb_bytes=16*MIB, smb_verified_bytes=16*MIB, read_max_bytes=cap,
                   negotiated_read_bytes=read(case/"negotiate.json")["negotiated_read_write_trans"][0],
                   tx_message_bytes_histogram=hist, provider="nettle", provider_requested="software",
                   tx_profile=mode, provider_evidence="verified_tx_route", calls=calls,
                   outer_start_ns=start, outer_end_ns=end,
                   tx_entry_thread_cpu_ns=sum(c["thread_cpu_ns"] for c in calls))
        if mode == "stream32":
            row.update(explicit_copy_bytes=0, scratch_peak_bytes=232, internal_limit=32768,
                       batches_per_response=257, encrypt_calls_per_response=259)
        rows.append(complete(row))
        sources[f"r{i}_trace"] = sha(raw)
        sources[f"r{i}_proof"] = sha((case/"proof.json").read_bytes())
    return rows, sources, []


def verify_copy(rows):
    require(len(rows) == 2 or (len(rows)==1 and rows[0]["status"]=="interrupted"), "copy cases")
    for row, mode in zip(rows, ["stock","stream32"]):
        if row["status"] == "interrupted":
            require(row["tx_profile"] == mode and row["planned_windows"] == 2 and row["integrity"] is None,
                    "incomplete copy proof")
            continue
        calls = row["calls"]
        require(row["tx_profile"] == mode and len(calls) == 2 and row["outer_start_ns"] < row["outer_end_ns"]
                and row["integrity"] and row["provider"] == "nettle" and row["smb_bytes"] == 16*MIB
                and row["negotiated_read_bytes"] == 8*MIB and row["tx_message_bytes_histogram"] == geometry(8*MIB)
                and all(x["message_bytes"] == 8*MIB+80 and x["thread_cpu_ns"] > 0 and x["nas_elapsed_ns"] > 0
                        for x in calls), "copy verification")

        require(calls[0]["nas_start_ns"] + calls[0]["nas_elapsed_ns"] <= calls[1]["nas_start_ns"]
                and row["tx_entry_thread_cpu_ns"] == sum(x["thread_cpu_ns"] for x in calls),
                "response overlap or CPU mismatch")
        if mode == "stock":
            require(row["explicit_copy_bytes"] is row["scratch_peak_bytes"] is None, "unknown copies")
        else:
            require(row["explicit_copy_bytes"] == 0 and row["scratch_peak_bytes"] == 232
                    and row["internal_limit"] == 32768 and row["batches_per_response"] == 257
                    and row["encrypt_calls_per_response"] == 259, "stream quantities")




SITE = ("b1-sites-01", "b1-sites-02", "b1-sites-03")
PROBE = ("b1-probe-01", "b1-probe-02") + SITE


def probe(folder, batch):
    sys.path.insert(0, str(HERE.parent/"memory-8m"))
    import reduce_b1
    run = read(folder/"run.json")
    rows = []
    hashes = {"probe":run["probe_sha256"], "runner":run["hashes"]["fault_probe.py"],
              "plan":sha((folder/"run.json").read_bytes())}
    if batch in SITE:
        import site_records
        hashes.update({k:run["hashes"][k] for k in ("sites.py","sites.c","sites_continuous.py")})
        items = site_records.continuous(folder,batch,run)
    else:
        items = reduce_b1.read_batch(folder)
    for item in items:
        i = item["sequence"]
        case = folder/f"case-{i:02d}"
        hashes[f"reduction_{i}"] = sha(encode(item))
        row = dict(session_id=batch, run_id=f"r{i}", window_id="w1",
                   pair_id=f"{batch}-{item['arm']}-{run['plan'][i-1]['replica']}",
                   provider_requested=item["arm"], md_state="idle", nfs_offer_Bps=0, nfs_bytes=0)
        if item["status"] == "interrupted":
            row = interrupted(case, row, len(run["plan"]))
        else:
            row.update(status="success", smb_bytes=16*MIB, smb_verified_bytes=16*MIB,
                       read_max_bytes=122880, integrity=True, tx_message_bytes_histogram=geometry(122880),
                       provider=item["provider"], provider_evidence="verified_diagnostic",
                       outer_start_ns=item["client_start_ns"], outer_end_ns=item["client_end_ns"],
                       clock_hz=item["clk_tck"], nas_span_ms=item["nas_span_ms"],
                       nas_busy_ticks=item["nas_busy_ticks"], nas_softirq_ticks=item["nas_softirq_ticks"],
                       instrumented=item["timing"])
            proof = read(case/"proof.json")["proof"]
            require(proof["cesa_ops"] == (137 if item["arm"] == "afalg" else 0)
                    and proof["fallback_ops"] == 0 and proof["verified_bytes"] == 16*MIB
                    and proof["provider_actual"] == row["provider"], "probe proof")
            row.update(cesa_ops=proof["cesa_ops"], fallback_ops=0,
                       negotiated_read_bytes=read(case/"negotiate.json")["negotiated_read_write_trans"][0])
            if batch in SITE:
                row.update(nas_cpu=item["nas_cpu"])
            if item["timing"] and batch in SITE:
                row.update(item["sites"])
                hashes[f"calls_{i}"] = sha((case/"aead.csv").read_bytes())
            elif item["timing"]:
                records = []
                faults = {"minor": [0,0,0,0], "major": [0,0,0,0]}
                for line in (case/"aead.csv").read_bytes().splitlines():
                    fields = list(map(int, line.split(b",")))
                    if fields[3] < 32768:
                        continue
                    for label, top, nested, empty in (("minor", 7, 16, 20), ("major", 11, 18, 21)):
                        timeline = [fields[k] for k in (empty, top, nested, nested+1, top+1)]
                        require(sorted(timeline) == timeline, "probe stage")
                        for n in range(4):
                            faults[label][n] += timeline[n+1]-timeline[n]
                    records.append(dict(nas_start_ns=fields[0], nas_end_ns=fields[1],
                                        thread_cpu_ns=fields[2], message_bytes=fields[3]))

                for label in faults:
                    stages = item["aead"][label]["thread_by_stage"]
                    names = ("empty", "before_contiguous", "inside_contiguous", "after_contiguous")
                    require(faults[label] == [stages[k]["total"] for k in names], "fault stage sums")
                hashes[f"calls_{i}"] = sha((case/"aead.csv").read_bytes())
                row.update(gnutls_thread_cpu_ns=item["aead"]["thread_cpu_ns"], calls=records,
                           minor=item["aead"]["minor"], major=item["aead"]["major"])
        rows.append(complete(row))
    return rows, hashes, []


def verify_probe(row):
    if row["status"] == "interrupted":
        require(row["stop_reason"] == "case_incomplete" and row["gnutls_thread_cpu_ns"] is None,
                "incomplete probe")
        return
    require(row["outer_start_ns"] < row["outer_end_ns"] and row["integrity"]
            and row["smb_bytes"] == row["smb_verified_bytes"] == 16*MIB, "probe bytes")
    if row["session_id"] in SITE:
        import site_records
        site_records.audit_cpu(row)
    if row["instrumented"] and row["session_id"] in SITE:
        site_records.verify(row, [122960]*136+[65616], ordered=row["session_id"]=="b1-sites-01")
    elif row["instrumented"]:
        calls = row["calls"]
        require([c["message_bytes"] for c in calls] == [122960]*136+[65616]
                and all(a["nas_end_ns"] <= b["nas_start_ns"] for a,b in zip(calls,calls[1:]))
                and sum(c["thread_cpu_ns"] for c in calls) == row["gnutls_thread_cpu_ns"], "probe calls")
        for field in ("minor", "major"):
            p = row[field]
            parts = p["thread_by_stage"]
            require(p["process_span"] == p["process_between_brackets"] + p["process_inside_brackets"]
                    and p["thread_inside_brackets"] == sum(parts[k]["total"] for k in
                        ("before_contiguous","inside_contiguous","after_contiguous")), "probe fault totals")
            for stage in parts.values():
                hist = stage["full_histogram"]
                require(sum(hist.values()) == 136 and stage["tail"] + sum(int(k)*v for k,v in hist.items())
                        == stage["total"], "probe fault histogram")
    else:
        require("calls" not in row and row["gnutls_thread_cpu_ns"] is None, "probe off")



def metadata(batch, rows, sources, windows, tcp):
    return dict(schema_version="sim06-smb-v1", campaign_id="smb-8m", batch_id=batch,
                source_kind="physical", source_base=BASE, source_sha256=sources,
                build_sha=KERNEL, config=CONFIG, clock=dict(CLOCK, tcp="nas-monotonic"),
                units=dict(time="ns", bytes="B", rss="KiB", tcp_retrans="segments"),
                fit_allowed=False, timing_eligible=batch in TIMED, records=len(rows),
                file_hashes={"windows.jsonl":sha(windows), "tcp.jsonl":sha(tcp)},
                clock_alignment=None, missing_reason={"clock_alignment":"not_calibrated"})


def verify_timed(row):
    fields = ("session_id run_id window_id dashboard before after smb_bytes nfs_bytes md_state "
              "counter_busy_ns eth_delta smb_first_progress_ns pair_id status smb_status smb_progress "
              "smb_duration_ns smb_start_ns integrity smb_verified_bytes smb_post_cutoff_bytes stage "
              "nfs_offer_Bps read_max_bytes tx_profile provider_requested provider_evidence missing_reason")
    if row["session_id"] == OBSERVED:
        fields += (" read_completions pending_requests completed_bytes contiguous_bytes sink_bytes"
                   " out_of_order_count read_lengths read_events child_group")
        metrics = observer.read_stats(row["read_events"], row["start_ns"])
        require(all(row[k] == value for k, value in metrics.items()), "READ summary")
        require(row["child_group"] == observer.summarize(row["child_group"]["records"]), "group")
        observer.report(row)
    require(set(row) == set(fields.split()) | set(FIELDS), "timed fields")
    require(row["status"] in ("success", "timeout","no_progress") and row["md_state"] == "idle"
            and row["smb_status"] in ("bench_cutoff","complete","timeout","protocol_timeout")
            and (row["status"] == "timeout") == (row["smb_status"] in ("timeout","protocol_timeout"))
            and all(uint(row[k]) for k in ("smb_bytes", "smb_post_cutoff_bytes", "nfs_bytes"))
            and row["provider_evidence"] == "separate_diagnostic", "outcome")
    for key in ("cache_before","cache_after"):
        for service, measurement in row[key].items():
            require(service in ("smb","nfs") and set(measurement) == {"page_bytes","pages","resident"}
                    and all(map(uint, measurement.values())) and measurement["resident"] <= measurement["pages"]
                    and measurement["page_bytes"] > 0, "cache")
    for endpoint in (row["before"], row["after"]):
        require(set(endpoint) == set("uptime_ns uptime_end_ns cpu_ticks clk_tck irq mem_available_kib "
                "ethernet eth_uptime_ns eth_send_ns eth_reply_ns".split())
                and set(endpoint["ethernet"]) == set(PORT.split())
                and set(endpoint["irq"]) == {"storage", "eth", "cesa"}
                and uint(endpoint["mem_available_kib"]), "endpoint fields")
    require(set(row["missing_reason"]) == {k for k, v in row.items() if v is None}, "missingness")
    require(row["integrity"] is (True if row["smb_bytes"]+row["smb_post_cutoff_bytes"] else None)
            and row["smb_bytes"] == row["smb_verified_bytes"] and row["provider"] is None
            and (row["smb_progress"][-1][1] if row["smb_progress"] else 0) == row["smb_bytes"]
            and (row["status"]=="timeout" or (row["status"]=="success")==bool(row["smb_progress"]))
            and row["worker_cpu_ns"] is None and (row["session_id"] == OBSERVED or row["read_actual_bytes"] is None)
            and row["negotiated_read_bytes"] == row["read_max_bytes"], "timed attribution")
    require(row["useful_ns"] == row["coverage_ns"] == min(row["end_ns"]-row["start_ns"], 60*10**9)
            and all(row["start_ns"] <= s["start_ns"] < row["start_ns"] + row["useful_ns"]
                    for s in row["dashboard"]), "coverage")
    metrics = counters(row["before"], row["after"]) | percentiles(row["dashboard"])
    metrics.update(progress_stats(row["smb_progress"], row["smb_duration_ns"]))
    for key, value in metrics.items():
        require(value == row[key], key)


def validate(folder):
    m = read(folder/"manifest.json")
    windows, tcp = ((folder/name).read_bytes() for name in ("windows.jsonl", "tcp.jsonl"))
    rows = [decode(s) for s in windows.splitlines()]
    sockets = [decode(s) for s in tcp.splitlines()]
    batch, sources = m["batch_id"], m["source_sha256"]
    require(rows and encode(m) == encode(metadata(batch, rows, sources, windows, tcp)), "manifest")

    if batch == DIAG:
        require((rows, sources, sockets) == diagnostic(), "diagnostic mismatch")
        return rows
    require(batch in TIMED + B1 + PACE + PROBE + (COPY_DIAG, OBSERVED), "unknown batch")
    require(all(re.fullmatch(r"[a-f0-9]{64}", s) for s in sources.values()), "source hash")
    if batch in PROBE:
        require(not sockets, "unexpected TCP")
        for row in rows:
            verify_probe(row)
        return rows
    if batch == COPY_DIAG:
        require(not sockets, "unexpected TCP")
        verify_copy(rows)
        return rows
    if batch.startswith("p2-"):
        validate_copy_sources(sources)
    if batch == "b1-geometry-01":
        audit_geometry(rows)
    if batch in PACE:
        import pace_reduce
        pace_reduce.verify(rows, batch)
    if batch.startswith("p0"):
        sequence = [("opening", "afalg", "r4", 8*MIB, "opening")]
        for pair in (1, 2, 3):
            for arm in (("software","afalg") if pair != 2 else ("afalg","software")):
                sequence.append(("comparison", arm, "r4", 122880, str(pair)))
        sequence.append(("closing", "afalg", "r4", 8*MIB, "closing"))
    else:
        sequence = [("copies", "software", mode, 8*MIB, str(pair)) for pair in (1,2,3)
                    for mode in (("stock", "stream32") if pair != 2 else ("stream32", "stock"))]
    if batch == OBSERVED:
        sequence = sequence[:2]
    require(batch in B1 + PACE or len(rows) == len(sequence) or
            (rows[-1]["status"] == "interrupted" and len(rows) < len(sequence)
             and rows[-1]["planned_windows"] == len(sequence)), "plan coverage")
    prior = last_counter = last_eth = 0
    expected = set()
    for i, row in enumerate(rows, 1):
        if row["status"] == "interrupted":
            require(row["session_id"] == batch and row["run_id"] == f"r{i}" and row["window_id"]=="w1"
                    and row["stop_reason"] == "case_incomplete" and row["worker_cpu_ns"] is None
                    and row["integrity"] is None and row["smb_bytes"] is None and row["planned_windows"] >= i,
                    "incomplete case")
            continue
        require(row["session_id"] == batch and row["run_id"] == f"r{i}" and row["window_id"]=="w1"
                and prior <= row["start_ns"] < row["end_ns"], "application order")
        require(last_counter < row["before"]["uptime_ns"] and last_eth < row["before"]["eth_uptime_ns"],
                "overlapping NAS intervals")
        last_counter = row["after"]["uptime_end_ns"]
        last_eth = row["after"]["eth_uptime_ns"]
        if batch in B1 + PACE:
            audit_worker(row)
            stats = counters(row["before"], row["after"]) | percentiles(row["dashboard"])
            require(all(row[k]==v for k,v in stats.items()), "B1 counters")
            prior = row["end_ns"]
            expected.update([(row["run_id"], "smb"), (row["run_id"], "nfs")])
            continue
        stage, arm, profile, cap, pair = sequence[i-1]
        offer = 0 if "solo" in batch else (None if "free" in batch else 8*MIB)
        require((row["stage"], row["provider_requested"], row["tx_profile"], row["read_max_bytes"],
                 row["pair_id"], row["nfs_offer_Bps"]) == (stage, arm, profile, cap, f"{batch}-{pair}", offer),
                "plan order")
        verify_timed(row)
        prior = row["end_ns"]
        expected.add((row["run_id"], "smb"))
        if row["nfs_offer_Bps"] != 0:
            expected.add((row["run_id"], "nfs"))
    for s in sockets:
        require(s["session_id"] == batch and s["window_id"] == "w1" and s["first_ns"] < s["last_ns"],
                "socket identity")
        require((s["run_id"], s["protocol"]) in expected, "extra socket")
        expected.remove((s["run_id"], s["protocol"]))
        if s["continuous"]:
            delta = {k:s["after"][k]-s["before"][k] for k in TCP.split()}
            require(delta == s["delta"] and min(delta.values()) >= 0, "TCP delta")
        else:
            require(s["before"] is s["after"] is s["delta"] is None, "socket unavailable")
    require(not expected, "socket coverage")
    return rows


def publish(dest, batch, rows, sources, sockets):
    windows, tcp = (b"".join(map(encode, xs)) for xs in (rows, sockets))
    manifest = metadata(batch, rows, sources, windows, tcp)
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    (dest/"windows.jsonl").write_bytes(windows)
    (dest/"tcp.jsonl").write_bytes(tcp)
    (dest/"manifest.json").write_bytes(encode(manifest))
    validate(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--create", choices=[DIAG, COPY_DIAG, OBSERVED, *TIMED, *B1, *PACE, *PROBE])
    parser.add_argument("--source", type=Path, help="closed private timed directory")
    args = parser.parse_args()
    if args.source and args.create == DIAG:
        check_private_diagnostic(args.source)
    if args.create:
        if args.create != DIAG and not args.source:
            parser.error("--source is required for timed batches")
        convert = memory if args.create in B1 else timed
        if args.create == DIAG:
            data = diagnostic()
        elif args.create in PACE:
            import pace_reduce
            data = pace_reduce.convert(args.source, args.create)
        elif args.create in PROBE:
            data = probe(args.source, args.create)
        elif args.create == COPY_DIAG:
            data = copy_rows(args.source)
        else:
            data = convert(args.source, args.create)
        publish(args.output, args.create, *data)
    rows = validate(args.output)
    print("Validated", len(rows), "windows, manifest", sha((args.output/"manifest.json").read_bytes()))


if __name__ == "__main__":
    main()
