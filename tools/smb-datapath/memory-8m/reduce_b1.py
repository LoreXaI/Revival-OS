"""Read a closed, private B1 batch. Emit only anonymous case details and aggregates."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from statistics import median

import fault_runner as b1
from fault_runner import check


def load(path):
    return json.loads(path.read_text())


def stream(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def numeric(src, keys, nullable=False):
    out = {k: src[k] for k in keys}
    check(all((nullable and v is None) or (type(v) is int and v >= 0) for v in out.values()),
          "invalid numeric fields")
    return out


def public_point(p):
    item = numeric(p, ("user", "system", "minflt", "majflt", "cminflt", "cmajflt", "cutime", "cstime",
                      "threads", "clk_tck", "rss_kib", "uptime_ns", "uptime_end_ns", "send_ns", "reply_ns"))
    absent = {}
    for key, fields in (("status_kib", b1.STATUS), ("memory_kib", b1.MEM), ("vmstat", b1.VM),
                        ("pressure_total_us", b1.PSI)):
        item[key] = numeric(p[key], fields, nullable=True)
        absent.update({field: "unavailable" for field, value in item[key].items() if value is None})
    check(item["rss_kib"] == item["status_kib"]["VmRSS"] and item["reply_ns"] > item["send_ns"]
          and item["uptime_end_ns"] >= item["uptime_ns"] and item["clk_tck"] > 0, "bad point")
    return dict(item, missing_reason=absent)


def get_record(row, program, slot):
    keys = ("slot", "planned_ns", "sent_ns", "flushed_ns", "lateness_ns", "pull_begin_ns", "pull_end_ns",
            "first_submit_ns", "first_recv_ns", "first_sink_ns", "last_sink_ns", "get_duration_ns",
            "max_active_sink_gap_us", "max_read_gap_ns", "max_contiguous_gap_ns", "first_read_ns",
            "first_contiguous_ns", "out_of_order_count", "peak_outstanding_bytes", "credit_blocked_checks",
            "local_bytes", "verified_ns")
    item = numeric(row, keys)
    size = program["get_bytes"]
    full, residue = divmod(size, b1.CAP)
    expected = {str(b1.CAP): full, str(residue): 1}
    check(row["decision"] == "submit" and row["slot"] == slot and row["read_lengths"] == expected
          and row["local_bytes"] == size and row["digest_match"] is True
          and re.fullmatch("[a-f0-9]{64}", row["sha256"]), "unverified GET")
    check(row["planned_ns"] <= row["sent_ns"] <= row["flushed_ns"]
          <= row["planned_ns"] + program["max_dispatch_delay_ns"]
          and row["first_read_ns"] == row["first_recv_ns"] - row["sent_ns"]
          and row["first_contiguous_ns"] == row["first_sink_ns"] - row["sent_ns"]
          and row["sent_ns"] <= row["first_recv_ns"] <= row["last_sink_ns"]
          <= row["pull_end_ns"] <= row["verified_ns"], "GET timing mismatch")
    return dict(item, read_lengths=expected, sha256=row["sha256"], digest_match=True)


def timed(folder, sequence, program):
    phase, = stream(folder / "phases.jsonl")
    attempt = load(folder / "attempt.json")
    check(phase["status"] == "observed" and phase["schedule_met"] and attempt["eligible"] is True
          and attempt["validated_tree_before_and_after"] is True and phase["nfs"]["verified"] is True,
          "not a complete, verified case")
    raw = stream(folder / "worker-points.private.jsonl")
    check(raw[0] == phase["worker_before"] and raw[-1] == phase["worker_after"], "endpoint mismatch")
    points = [public_point(p) for p in raw]
    n = len(program["get_offsets_s"])
    per_get = program.get("sample_after_get", True)
    check(type(per_get) is bool, "invalid sampling mode")
    internal = (n or 3) if per_get else 0
    labels = ["window_start"] + [("get-" if n else "idle-") + f"{i+1:02d}" for i in range(internal)] + ["window_end"]
    check([p["label"] for p in raw] == labels, "missing or reordered worker point")
    segments = [dict(b1.delta(a, b), through=b["label"]) for a, b in zip(raw, raw[1:])]
    check(segments == stream(folder / "segments.jsonl"), "segment mismatch")
    total = b1.delta(raw[0], raw[-1])
    cpu = round((total["user"] + total["system"]) * b1.SEC / total["clk_tck"])
    worker = phase["worker"]
    check(worker == attempt["worker"] and worker["minor_faults"] == total["minflt"]
          and worker["major_faults"] == total["majflt"] and worker["worker_cpu_ns"] == cpu,
          "worker mismatch")
    schedule = stream(folder / "schedule.jsonl") if (folder / "schedule.jsonl").exists() else []
    check(len(schedule) == n, "schedule mismatch")
    gets = [get_record(r, program, i+1) for i, r in enumerate(schedule)]
    for i, get in enumerate(gets):
        segment = i if per_get else 0
        check(raw[segment]["reply_ns"] <= get["sent_ns"] <= get["pull_end_ns"] <= raw[segment+1]["send_ns"],
              "GET outside worker segment")
    check(attempt["verified_bytes"] == phase["smb_bytes"] == sum(g["local_bytes"] for g in gets)
          and attempt["nfs_verified_bytes"] == phase["nfs_bytes"] == phase["nfs"]["delivered_bytes"],
          "byte mismatch")
    check(phase["cache_before"]["nfs-data"]["page_bytes"] == phase["cache_after"]["nfs-data"]["page_bytes"]
          == attempt["page_bytes"] > 0, "page size")
    events = Counter()
    for line in (folder / "trace.txt").read_bytes().splitlines():
        check(re.fullmatch(rb"[a-z-]+ [0-9]{1,10}", line), "invalid trace")
        event, size = line.decode("ascii").split()
        events[event, int(size)] += 1
    arm = program["provider"]
    b1.check_trace(events, arm, program["get_bytes"], n)
    provider = load(folder / "provider.json")["provider_actual"]
    expected = ("nettle_by_verified_process_configuration" if arm == "software" else "cesa_for_observed_full_size")
    check(provider == (expected if n else None), "provider mismatch")
    close = numeric(load(folder / "close.json"), ("first_ns", "last_ns"))
    check(raw[-1]["reply_ns"] <= close["first_ns"] <= close["last_ns"], "invalid close")
    counts = numeric(attempt, ("verified_bytes", "nfs_verified_bytes", "page_bytes"))
    return dict(sequence=sequence, replica=program["replica"], arm=arm, status="observed",
                provider=provider, **counts, worker_cpu_ns=cpu, minor=total["minflt"], major=total["majflt"],
                first_read_ns=gets[0]["first_read_ns"] if gets else None, gets=gets,
                points=points, segments=segments, close=close, worker_continuous=True, sample_after_get=per_get)


def probe(folder, sequence, program):
    import fault_probe

    r = load(folder / "result.json")
    proof = load(folder / "proof.json")
    check(program["arm"] in ("software", "afalg") and program["replica"] in (1, 2)
          and type(program["timing"]) is bool and all(program[k] == r[k] for k in ("arm", "replica", "timing")),
          "probe plan differs")
    provider = "cesa" if program["arm"] == "afalg" else "nettle"
    check(r["provider"] == provider == proof["proof"]["provider_actual"]
          and proof["wire"]["verified_bytes"] == 16*b1.MIB
          and proof["proof"]["wire_matches"] is True, "probe proof differs")
    item = dict(sequence=sequence, replica=program["replica"], arm=program["arm"], status="observed",
                provider=provider, verified_bytes=16*b1.MIB, timing=program["timing"],
                **numeric(r, ("client_start_ns", "client_end_ns", "client_wall_ns", "nas_span_ms",
                              "nas_busy_ticks", "nas_softirq_ticks", "clk_tck")))
    if not program["timing"]:
        check(r["aead"] is None, "instrumentation in off case")
        return dict(item, aead=None)
    rows = []
    for line in (folder / "aead.csv").read_bytes().splitlines():
        check(re.fullmatch(rb"(?:[0-9]{1,20},){21}[0-9]{1,10}", line), "probe CSV row")
        fields = list(map(int, line.split(b",")))
        check(fields[5] == 0 and fields[0] <= fields[1], "probe call failed")
        if fields[3] >= 32768:
            check(fields[15] == fields[3], "inner data length")
            rows.append(fields)
    check([x[3] for x in rows] == [122960]*136+[65616] and all(x[4] == 3 for x in rows)
          and all(a[1] <= b[0] for a, b in zip(rows, rows[1:])), "probe geometry")
    counters = [x[6:] for x in rows]
    aead = dict(minor=fault_probe.split_faults(counters), major=fault_probe.split_faults(counters, True),
                thread_cpu_ns=sum(x[2] for x in rows), full_median_cpu_ns=median(x[2] for x in rows[:-1]),
                message_bytes=sum(x[3] for x in rows), calls=len(rows))
    checked = r["aead"]
    for field in ("minor", "major"):
        check(json.loads(json.dumps(aead[field])) == checked[field], "fault replay mismatch")
    check(aead["full_median_cpu_ns"] == checked["full"]["thread_cpu_median_ns"]
          and all(aead[key] == checked["combined"][key] for key in ("thread_cpu_ns", "message_bytes", "calls")),
          "CPU replay mismatch")
    return dict(item, aead=aead)


def read_batch(batch):
    check(load(batch / "cleanup.json")["verified"] is True and not (batch / "scope.private.json").exists(),
          "batch cleanup unverified")
    plan = load(batch / "run.json")["plan"]
    is_probe = not (batch / "b1-program.json").exists()
    if not is_probe:
        check(plan == load(batch / "b1-program.json")["plan"] and plan in [b1.plan(p) for p in b1.PLANS],
              "unknown plan")
    else:
        check(batch.name.startswith("b1-probe-") and len(plan) in (2, 8), "unknown probe")
    folders = sorted(batch.glob("case-*"))
    check(0 < len(folders) <= len(plan), "unknown case count")
    rows = []
    for i, folder in enumerate(folders, 1):
        program = plan[i-1]
        check(folder.name == f"case-{i:02d}", "unexpected ordinal")
        if (folder / "attempt.json").exists() and load(folder / "attempt.json").get("status") == "interrupted":
            arm = program.get("provider", program.get("arm"))
            check(arm in ("software", "afalg"), "unknown provider")
            rows.append(dict(sequence=i, arm=arm, status="interrupted", missing_reason="case_incomplete"))
        else:
            rows.append((probe if is_probe else timed)(folder, i, program))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    args = parser.parse_args()
    print(json.dumps(read_batch(args.batch), indent=2, allow_nan=False))
