# SPDX-License-Identifier: GPL-3.0-or-later
"""Additive SIM-06 export for the closure campaign, from closed private batches."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import sys

import plan
import fixed

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "qualification-8m"))
import exchange as x
import observed as observer
sys.path.pop(0)
from exchange import require, read, encode, sha, ns

def proof_sources(name):
    folder = Path(plan.__file__).resolve().parent / "sim06" / name
    m = read(folder/"manifest.json")
    require(m["batch_id"] == name and m["fit_allowed"] is False, "diagnostic manifest")
    for filename in ("windows.jsonl", "tcp.jsonl"):
        require(sha((folder/filename).read_bytes()) == m["file_hashes"][filename], "diagnostic digest")
    return m["source_sha256"]


PROVIDER = proof_sources("closure-provider")
COPY = proof_sources("closure-copy-diag")
PROOFS = [PROVIDER[f"r{i}_proof"] for i in range(1,7)] + [COPY["r1_proof"], COPY["r2_proof"]]
VM = "pswpin pswpout pgmajfault pgsteal_kswapd pgsteal_direct pgscan_kswapd pgscan_direct"
BASIC = ("case.json", "phases.jsonl", "telemetry-1.json", "tcp-1.json", "events.jsonl",
         "session.json", "negotiate.json")
EXTRA = ("read-summary.json", "read-timeline.csv", "workers.jsonl", "worker-sampler.json")


def plans():
    return plan.plans() | plan.fixed_plans()


def storage(phase):
    a, b = phase["before"], phase["after"]
    require(a["array_diskseq"] == b["array_diskseq"] and len(a["members"]) == 2, "array")
    for first, last in zip(a["members"], b["members"], strict=True):
        require(first["diskseq"] == last["diskseq"], "member continuity")
    sectors = [[p["array_stat"][2], *(m["stat"][2] for m in p["members"])] for p in (a, b)]
    delta = [y - x for x, y in zip(*sectors)]
    require(delta == [phase["md_read_sectors"], *phase["member_read_sectors"]], "sector deltas")
    return dict(sectors=sectors, read_sectors=delta, vm=[x.take(p["vm"], VM) for p in (a, b)],
                cold_start=phase["cold_start"], warm_verified=phase["warm_verified"])


def sampler(case):
    group = observer.children(case)
    extra = []
    for line in (case/"workers.jsonl").read_bytes().splitlines():
        p = x.decode(line)
        tasks = [g for g in p["groups"] if g["stable"] and g["pid"] == p["master"]]
        master, = tasks
        extra.append(dict(master_rss_kib=master["VmRSS"], **x.take(p, "missed observer_cpu_ns")))
    return group, extra


def group_stats(group, extra):
    records = group["records"]
    sums = []
    for point, detail in zip(records, extra, strict=True):
        require(all(map(x.uint, detail.values())), "sampler")
        sums.append(detail["master_rss_kib"] + sum(t["VmRSS"] for t in point["children"]))
    return dict(sampled_group_max_rss_kib=max(sums),
                observer_cpu_delta_ns=extra[-1]["observer_cpu_ns"] - extra[0]["observer_cpu_ns"],
                max_sampling_gap_ns=max(b["begin_ns"] - a["begin_ns"] for a, b in zip(records, records[1:])),
                unstable_tasks=sum(point["unstable"] for point in records))


def reads(case, row):
    start, cap = row["start_ns"], row["read_max_bytes"]
    last = start
    events = []
    with (case/"read-timeline.csv").open() as fo:
        for record in csv.DictReader(fo):
            now = int(record["end_ns"])
            if now > start + row["useful_ns"]:
                break
            kind = record["event"]
            if kind not in ("submit", "recv", "sink"):
                continue
            require(last <= now and int(record["status"]) == 0, "client event")
            last = now
            if kind == "submit":
                require(int(record["cipher_id"]) == 1 and int(record["max_read"]) == cap, "client profile")
            events.append([kind, now] + [int(record[k]) for k in ("seq", "offset", "length", "result")])
    stats = observer.read_stats(events, start)
    summary = read(case/"read-summary.json")
    require(stats["read_lengths"] == summary["actual_completed_lengths"]
            and summary["negotiated_read_bytes"] == cap and summary["ccm_cipher"], "client summary")
    return dict(stats, read_events=events)


def design(batch, index, p):
    pair = p["pair"] or p["stage"]
    return dict(session_id=batch, run_id=f"r{index}", window_id="w1", pair_id=f"{batch}-{pair}",
                provider_requested=p["provider"], read_max_bytes=p["cap"], tx_profile=p["tx"],
                stage=p["stage"], nfs_offer_Bps={None:0, 0:None, 8:8*x.MIB}[p["offer"]])


def solo_status(case):
    data = read(case/"tcp-1.json")
    status = data["services"]["nfs"]["status"]
    a,b = [bool(t["nfs"]["sockets"]) for t in data["points"]]
    if not (a and b):
        expected = "absent" if not (a or b) else ("missing_first" if b else "missing_last")
        require(status == expected, "NFS absence")
    else:
        require(status in ("single_pair","multiple","counter_decrease","cookie_change"),"NFS presence")
    return status


def sockets_for(case, ids, p):
    # The existing NFS mount may leave a measured connection open during SMB-only work.
    flows = x.flows(case, ids)
    if p["offer"] is None:
        for flow in flows:
            if flow["protocol"] == "nfs":
                flow["scope"] = "no_offered_workload"
    return flows


def partial(case, batch, i, p, count, absent):
    identity = dict(design(batch, i, p), closure=dict(plan=p))
    if (case/"attempt.json").exists() and read(case/"attempt.json")["status"] == "interrupted":
        row = x.interrupted(case, identity, count)
    else:
        require(absent and (case/"case.json").is_file(), "missing case")
        row = dict(identity, status="interrupted", stop_reason="telemetry_missing", planned_windows=count,
                   smb_bytes=None, integrity=None, smb_verified_bytes=None)
        row["missing_reason"] = {k:"telemetry_missing" for k,v in row.items() if v is None}
    if absent:
        row["closure"]["missing_files"] = absent
    if (case/"phases.jsonl").is_file():
        phase = read(case/"phases.jsonl")
        smb = phase.get("smb",{})
        if smb.get("status") in ("complete","bench_cutoff","protocol_timeout","timeout","client_error"):
            row["smb_status"] = smb["status"]
        if type(smb.get("digest_match")) is bool:
            row["closure"]["partial_digest_match"] = smb["digest_match"]
        if type(phase.get("schedule_met")) is bool:
            row["closure"]["schedule_met"] = phase["schedule_met"]
    if p["offer"] == 0:
        row["missing_reason"]["nfs_offer_Bps"] = "uncapped"
    return x.complete(row)


def timed(case, batch, index, p):
    config = read(case/"case.json")
    keys = "read_max_bytes nfs_offer provider_arm sequence seconds kernel_notes_sha256 rx_usec tx_usec"
    require([config[k] for k in keys.split()] == [p["cap"], p["offer"], p["provider"], index,
            60, x.KERNEL, 250, 0], "configuration")
    for k in ("arm", "tx", "pair", "block", "comparison", "stage", "observed"):
        require(config[k] == p[k], "plan mismatch " + k)
    probe = ("client READ trace and worker samples; provider trace disabled" if p["observed"]
             else "provider and READ trace disabled")
    if p["stage"] == "fixed":
        probe = "READ trace and worker endpoint counters; provider trace disabled"
    require(config["probe"] == probe, "instrumentation")
    neg, sess = read(case/"negotiate.json"), read(case/"session.json")
    require(neg["negotiated_read_write_trans"][0] == p["cap"] and neg["dialect"] == "3.1.1"
            and neg["server_requires_signing"] and sess["ccm128"] == sess["cmac"] == 1, "SMB profile")

    ident = design(batch, index, p)
    row, phase = x.observed(case, ident)
    require(phase["seconds"] == 60, "duration")
    ids = {key:ident[key] for key in ("session_id", "run_id", "window_id")}
    if p["stage"] == "fixed":
        row["closure"] = dict(plan=p, storage=storage(phase))
        fixed.fixed(x, case, row, phase, p)
        return x.complete(row), sockets_for(case, ids, p)
    s = phase["smb"]
    require(s["delivered_bytes"] == row["smb_bytes"] <= s["local_bytes"], "SMB bytes")
    if p["offer"] is None:
        require(row["nfs_bytes"] == 0, "isolated workload")
    else:
        require(phase["nfs"]["verified"] and phase["nfs"]["delivered_bytes"] == row["nfs_bytes"], "NFS bytes")
    progress = [[ns(t), n] for t, n in s["progress"]]
    status = "success" if progress else "no_progress"
    if s["status"] in ("timeout", "protocol_timeout"):
        status = "timeout"
    row.update(status=status, smb_status=s["status"], smb_progress=progress, smb_duration_ns=ns(s["duration_s"]),
               smb_start_ns=ns(s["started_at"]), integrity=s["digest_match"], smb_verified_bytes=row["smb_bytes"],
               smb_post_cutoff_bytes=s["local_bytes"] - s["delivered_bytes"], negotiated_read_bytes=p["cap"],
               provider_evidence="separate_diagnostic", **x.progress_stats(progress, ns(s["duration_s"])))
    row["closure"] = dict(plan=p, storage=storage(phase), smb_return_ns=ns(s["returned_at"]))
    if p["offer"] is None:
        row["closure"]["nfs_tcp_status"] = solo_status(case)
    if p["observed"] and status == "success":
        row.update(reads(case, row))
        group, extra = sampler(case)
        row["child_group"] = group
        row["closure"].update(samples=extra, **group_stats(group, extra))
    missing = row.setdefault("missing_reason", {})
    for key in ("provider", "tx_message_bytes_histogram", "cesa_ops", "fallback_ops", "worker",
                "worker_cpu_ns", "first_read_ns", "max_read_gap_ns", "read_actual_bytes",
                "gnutls_thread_cpu_ns", "response_production_ns", "explicit_copy_bytes", "scratch_peak_bytes"):
        if row.get(key) is None:
            missing[key] = "probe_off" if not p["observed"] else "not_observed"
    if p["offer"] == 0:
        missing["nfs_offer_Bps"] = "uncapped"
    for k, v in row.items():
        if v is None:
            missing.setdefault(k, "no_samples")
    return x.complete(row), sockets_for(case, ids, p)


def verify_row(row, batch, index, p):
    for k, value in design(batch, index, p).items():
        require(row[k] == value, k)
    detail = row["closure"]
    require(detail["plan"] == p, "order")
    require(set(row["missing_reason"]) == {k for k, v in row.items() if v is None}, "missingness")
    if row["status"] == "interrupted":
        require(row["smb_bytes"] is row["integrity"] is row["smb_verified_bytes"] is None, "interrupted")
        return
    storage = detail["storage"]
    a, b = storage["sectors"]
    require(len(a) == len(b) == 3 and all(map(x.uint, a+b+storage["read_sectors"]))
            and [y-x for x, y in zip(a,b)] == storage["read_sectors"], "sectors")
    require(all(x.take(v, VM) == v for v in storage["vm"]), "memory")
    if p["stage"] == "fixed":
        return fixed.verify(x, row, p)
    base = row.copy()
    del base["closure"]
    if p["observed"] and row["status"] == "success":
        group = row["child_group"]
        for k, v in group_stats(group, detail["samples"]).items():
            require(v == detail[k], "group statistics")
        require((row["read_actual_bytes"] or 0) <= p["cap"], "READ cap")
        # Use the existing observer validator, whose special case is keyed by session ID.
        base["session_id"] = x.OBSERVED
    x.verify_timed(base)


def validate(batch, rows, tcp, sources):
    validate_plan(batch, rows, tcp, sources, plans()[batch])


def validate_plan(batch, rows, tcp, sources, schedule):
    require(0 < len(rows) <= len(schedule), "case count")
    require(all(re.fullmatch(r"[a-f0-9]{64}", s) for s in sources.values()), "source digest")
    require([sources[f"proof-{i}"] for i in range(1,9)] == PROOFS
            and sources["artifact-tx-buffers.arm.so"] == COPY["tx"]
            and sources["artifact-p2.py"] == COPY["runner"] and sources["artifact-serve-copy"] == COPY["launcher"],
            "diagnostic sources")
    expected = set()
    prior = 0
    for i, row in enumerate(rows, 1):
        p = schedule[i-1]
        verify_row(row, batch, i, p)
        if row["status"] == "interrupted":
            if row["stop_reason"] == "telemetry_missing":
                missing = row["closure"]["missing_files"]
                require(missing and all(f"r{i}-{name}" not in sources for name in missing), "missing coverage")
            else:
                require(sources[f"r{i}-attempt.json"] == row["attempt_sha256"], "interruption digest")
            continue
        require(prior <= row["start_ns"], "overlap")
        prior = row["end_ns"]
        expected.add((row["run_id"], "smb"))
        if p["offer"] is not None or row["closure"]["nfs_tcp_status"] != "absent":
            expected.add((row["run_id"], "nfs"))
    for s in tcp:
        key = (s["run_id"], s["protocol"])
        require(s["session_id"] == batch and s["window_id"] == "w1" and key in expected
                and s["first_ns"] < s["last_ns"], "TCP identity")
        expected.remove(key)
        background = s["protocol"] == "nfs" and schedule[int(s["run_id"][1:])-1]["offer"] is None
        require((s.get("scope") == "no_offered_workload") == background, "TCP scope")
        if s["continuous"]:
            delta = {k: s["after"][k]-s["before"][k] for k in x.TCP.split()}
            require(delta == s["delta"] and min(delta.values()) >= 0, "TCP delta")
        else:
            require(s["before"] is s["after"] is s["delta"] is None, "TCP continuity")
    require(not expected, "TCP coverage")


def metadata(batch, rows, sources, windows, tcp):
    m = x.metadata(batch, rows, sources, windows, tcp)
    if rows[0]["stage"] != "fixed":
        m["clock"]["worker"] = "nas-monotonic"
    m.update(source_base=plan.BASE, planned_windows=len(plans()[batch]),
             timing_eligible=any(not p["observed"] and p["stage"]=="copies" for p in plans()[batch]),
             comparison_windows=[r["run_id"] for r in rows if r["stage"] == "copies"
                                 and not r["closure"]["plan"]["observed"] and r["status"]=="success"
                                 and r["useful_ns"] == 60*10**9],
             uncertainty=dict(counter_tick_ns=10**7, file_sampling_nominal_ns=10**8,
                              alignment="no_cross_clock_conversion"),
             attribution="requested_profile_only", probes="per_window_plan")
    return m


def load(folder):
    m = read(folder/"manifest.json")
    windows, tcp = ((folder/name).read_bytes() for name in ("windows.jsonl", "tcp.jsonl"))
    rows = list(map(x.decode, windows.splitlines()))
    batch, sources = m["batch_id"], m["source_sha256"]
    require(encode(m) == encode(metadata(batch, rows, sources, windows, tcp)), "manifest")
    validate(batch, rows, list(map(x.decode, tcp.splitlines())), sources)
    return rows


def create(folder, batch, source):
    schedule = plans()[batch]
    run = read(source/"run.json")
    require(read(source/"cleanup.json")["verified"] is True and not (source/"scope.private.json").exists(), "batch open")
    require(run["plan"] == schedule, "unplanned batch")
    proof = read(source/"close-provenance.json")
    require(proof["proofs"] == PROOFS and proof["production_reference"] == "automatic at 8 MiB / stock",
            "diagnostic coverage")
    sources = {"artifact-"+k: v for k, v in proof["sha256"].items()}
    known = {"closure.py","p0.py","p2.py","matched.py","plan.py","serve-perf","serve-perf-software",
             "serve-perf-afalg","serve-copy","serve-copy-stream32","tx-buffers.arm.so"}
    require(known - {"matched.py"} <= set(proof["sha256"]) <= known, "artifact name")
    sources.update({f"proof-{i}":digest for i, digest in enumerate(PROOFS, 1)})
    for name in ("run.json", "cleanup.json", "close-provenance.json"):
        sources[name] = sha((source/name).read_bytes())
    rows, tcp = [], []
    count = len(list(source.glob("case-*")))
    require(count <= len(schedule), "extra cases")
    for i, p in enumerate(schedule[:count], 1):
        case = source/f"case-{i:02d}"
        files = list(BASIC)
        if p["stage"]=="fixed":
            files.extend(["attempt.json","schedule.jsonl"])
        elif p["observed"]:
            files.extend(EXTRA)
        absent = [name for name in files if not (case/name).is_file()]
        if absent or ((case/"attempt.json").exists() and read(case/"attempt.json")["status"] == "interrupted"):
            row = partial(case, batch, i, p, len(schedule), absent)
        else:
            row, sockets = timed(case, batch, i, p)
            tcp.extend(sockets)
        rows.append(row)
        parts = [f"get-{i:02d}.csv" for i in range(1, len(p.get("get_offsets_s", [])) + 1)]
        for name in (*BASIC, *EXTRA, *parts, "attempt.json", "schedule.jsonl", "dispatch.jsonl"):
            if (case/name).is_file():
                sources[f"r{i}-{name}"] = sha((case/name).read_bytes())
    validate(batch, rows, tcp, sources)
    windows, sockets = (b"".join(map(encode, xs)) for xs in (rows, tcp))
    m = metadata(batch, rows, sources, windows, sockets)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    (folder/"windows.jsonl").write_bytes(windows)
    (folder/"tcp.jsonl").write_bytes(sockets)
    (folder/"manifest.json").write_bytes(encode(m))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--create", choices=plans())
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    require(bool(args.create) == bool(args.source), "specify both --create and --source")
    if args.create:
        create(args.folder, args.create, args.source)
    print(dict(Counter(row["status"] for row in load(args.folder))))
