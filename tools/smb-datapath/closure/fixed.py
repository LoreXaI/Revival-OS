# SPDX-License-Identifier: GPL-3.0-or-later
"""Scheduled complete GETs, distinct from sampled prefixes at cutoff."""
from collections import Counter
import csv


def check(ok, label):
    if not ok:
        raise ValueError(label)


def worker(points):
    a, b = points
    check(a["clk_tck"] == b["clk_tck"] == 100 and a["uptime_end_ns"] < b["uptime_ns"]
          and a["reply_ns"] < b["send_ns"], "worker coverage")
    deltas = {key:b[key]-a[key] for key in ("user", "system", "minflt", "majflt")}
    check(min(deltas.values()) >= 0, "worker counters")
    return dict(points=points, worker_continuous=True, **deltas,
                worker_cpu_ns=10**7*(deltas["user"] + deltas["system"]))


def trace(path, cap):
    events = []
    with path.open() as stream:
        for record in csv.DictReader(stream):
            event = record["event"]
            if event not in ("submit", "recv", "sink"):
                continue
            if event == "submit":
                check(int(record["cipher_id"]) == 1 and int(record["max_read"]) == cap, "GET profile")
            check(int(record["status"]) == 0, "READ failure")
            events.append([event] + [int(record[k]) for k in ("end_ns","seq","offset","length","result")])
    return events


def get_stats(observer, events, sent, size, cap):
    full, tail = divmod(size, cap)
    hist = Counter({str(cap):full})
    if tail:
        hist[str(tail)] += 1
    stats = observer.read_stats(events, sent)
    check(stats["read_lengths"] == hist and stats["pending_requests"] == 0
          and stats["contiguous_bytes"] == stats["sink_bytes"] == size, "GET geometry")
    sink = [sent]
    peak = inflight = 0
    last = sent
    for kind, t, _, _, length, _ in events:
        check(t >= last, "GET event order")
        last = t
        if kind == "sink":
            sink.append(t)
        else:
            inflight += length if kind == "submit" else -length
            peak = max(peak, inflight)
    return dict(stats, peak_outstanding_bytes=peak, first_sink_ns=sink[1], last_sink_ns=sink[-1],
                max_contiguous_gap_ns=max(b-a for a,b in zip(sink,sink[1:])))


def fixed(x, case, row, phase, p):
    receipt = x.read(case/"attempt.json")
    check(receipt["status"] == "observed" and receipt["eligible"] and phase["schedule_met"]
          and phase["nfs"]["verified"] and phase["smb"]["digest_match"]
          and receipt["verified_bytes"] == row["smb_bytes"] == p["planned_bytes"]
          and receipt["nfs_verified_bytes"] == row["nfs_bytes"] == phase["nfs"]["delivered_bytes"],
          "schedule completion")
    a, b = phase["worker_before"], phase["worker_after"]
    check(all(a[k] == b[k] for k in ("master", "pid", "start")), "worker identity")
    fields = "clk_tck user system minflt majflt rss_kib uptime_ns uptime_end_ns send_ns reply_ns"
    w = worker([x.take(point, fields) for point in (a, b)])
    claimed = receipt["worker"]
    check(claimed == phase["worker"] and claimed["same_tree_worker"]
          and w["worker_cpu_ns"] == claimed["worker_cpu_ns"]
          and [w["user"], w["system"]] == claimed["delta_ticks"] and w["minflt"] == claimed["minor_faults"]
          and w["majflt"] == claimed["major_faults"], "worker deltas")
    gets = []
    actions = [x.decode(line) for line in (case/"schedule.jsonl").read_bytes().splitlines()]
    for i, action in enumerate(actions, 1):
        events = trace(case/f"get-{i:02d}.csv", p["cap"])
        check(action["digest_match"] and action["local_bytes"] == p["get_bytes"] and action["decision"] == "submit",
              "GET digest")
        stats = get_stats(x.observer, events, action["sent_ns"], p["get_bytes"], p["cap"])
        for k in ("first_sink_ns", "last_sink_ns", "read_lengths", "peak_outstanding_bytes"):
            check(stats[k] == action[k], k)
        times = x.take(action, "planned_ns sent_ns flushed_ns pull_begin_ns pull_end_ns verified_ns get_duration_ns")
        gets.append(dict(times, **stats, events=events, digest_match=True))
    row.update(status="success", smb_verified_bytes=row["smb_bytes"], integrity=True, worker=w, gets=gets,
               negotiated_read_bytes=p["cap"], worker_cpu_ns=w["worker_cpu_ns"], read_actual_bytes=p["cap"],
               first_read_ns=gets[0]["first_read_ns"], max_read_gap_ns=max(g["max_read_gap_ns"] for g in gets),
               smb_max_pause_ns=max(g["max_contiguous_gap_ns"] for g in gets),
               provider_evidence="separate_diagnostic")


def verify(x, row, p):
    check(row["integrity"] is True and row["status"] == "success" and row["provider"] is None
          and row["smb_verified_bytes"] == row["smb_bytes"] == p["planned_bytes"]
          and row["read_actual_bytes"] == row["negotiated_read_bytes"] == p["cap"]
          and row["coverage_ns"] == row["useful_ns"] == 60*10**9, "fixed work")
    counters = x.counters(row["before"], row["after"]) | x.percentiles(row["dashboard"])
    check(all(row[k] == v for k,v in counters.items()), "fixed counters")
    w = worker(row["worker"]["points"])
    check(w == row["worker"] and w["worker_cpu_ns"] == row["worker_cpu_ns"]
          and w["points"][0]["reply_ns"] <= row["start_ns"]
          and w["points"][1]["send_ns"] >= row["start_ns"] + row["useful_ns"], "fixed CPU")
    previous = row["start_ns"]
    for offset, g in zip(p["get_offsets_s"], row["gets"], strict=True):
        check(abs(g["planned_ns"]-row["start_ns"]-offset*10**9) <= 1 and g["digest_match"] is True
              and previous <= g["planned_ns"] <= g["sent_ns"] <= g["flushed_ns"] <= g["planned_ns"]+250000000
              and g["sent_ns"] <= g["pull_begin_ns"] <= g["events"][0][1]
              and g["events"][-1][1] <= g["pull_end_ns"] <= g["verified_ns"]
              and g["pull_end_ns"] <= row["start_ns"]+row["useful_ns"]
              and g["get_duration_ns"] == g["pull_end_ns"]-g["sent_ns"], "GET schedule")
        previous = g["verified_ns"]
        stats = get_stats(x.observer, g["events"], g["sent_ns"], p["get_bytes"], p["cap"])
        check(all(g[k] == v for k,v in stats.items()), "GET statistics")
    check(row["first_read_ns"] == row["gets"][0]["first_read_ns"]
          and row["max_read_gap_ns"] == max(g["max_read_gap_ns"] for g in row["gets"])
          and row["smb_max_pause_ns"] == max(g["max_contiguous_gap_ns"] for g in row["gets"]), "GET intervals")
