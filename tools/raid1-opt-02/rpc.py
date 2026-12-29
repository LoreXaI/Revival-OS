#!/usr/bin/env python3
"""Retrospective local RPC clocks. No classification of the SMB trial."""
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"raid1-opt-01"))
from custody import verify, need


def clocks(row, origin, watchers):
    start, stop = row["before_ns"], row["after_ns"]
    need(row["schema"] == "raid1-opt-02-census-rpc-v1" and start < stop, "RPC bounds")
    points = ["spawn_begin", "spawn_end", "stdin_complete", "first_stdout",
              "stdout_eof", "stderr_eof", "wait_begin", "wait_end", "process_end"]
    def delta(t):
        if t is not None:
            need(start <= t <= stop, "point outside RPC")
            return t - start
    stamps = {p: delta(row[p+"_ns"]) for p in points}
    lines = row["line_completions"]
    need(all(x["kind"] in ("edge","map1","map2","complete","other") for x in lines), "line")
    arrivals = [[x["kind"], delta(x["pc_ns"]), x["bytes"]] for x in lines]
    times = [stamps["spawn_begin"], stamps["spawn_end"], stamps["first_stdout"],
             *(x[1] for x in arrivals), stamps["stdout_eof"], stamps["wait_begin"], stamps["wait_end"]]
    observed = [n for n in times if n is not None]
    need(observed == sorted(observed), "clock inversion")
    if row["status"] == "ok":
        need(None not in times and row["ssh_rc"] == 0 and not row["stderr_bytes"] and
             row["wait_end_ns"] <= row["deadline_ns"], "local exit")
    extras = {}
    if "remote_marks" in row:
        marks = row["remote_marks"]
        labels = ["loader","body","smb-begin","smb-end"]
        labels_seen = [m["phase"] for m in marks]
        need(all(k in labels for k in labels_seen) and
             labels_seen == sorted(set(labels_seen),key=labels.index), "marker sequence")
        times = [delta(m["pc_ns"]) for m in marks]
        ticks = [m["uptime_cs"] for m in marks]
        need(times == sorted(times) and ticks == sorted(ticks), "marker clock")
        extras.update(marks=[dict(phase=k, arrival_ns=t, nas_from_first_cs=u-ticks[0])
                             for k,t,u in zip(labels_seen,times,ticks,strict=True)],
                      first_payload_ns=delta(row["first_payload_ns"]))
    return dict(**extras, side=row["side"], from_origin_ns=start-origin, duration_ns=stop-start,
                budget_ns=row["budget_ns"], status=row["status"], error=row["error"],
                ssh_rc=row["ssh_rc"], elapsed_ns=stamps, lines=arrivals,
                watch_inside={key: sum(start <= a <= b <= stop for a,b,_ in samples)
                              for key,samples in watchers.items()})


def align(watchers, origin, log, edges=None):
    # NAS uptime is truncated to 10 ms. Bound offset by each enclosing PC request/reply.
    tick = 10_000_000
    ranges = [(a-(n+1)*tick, b-n*tick) for stream in watchers.values() for a,b,n in stream]
    if not ranges:
        return None
    low, high = max(a for a,b in ranges), min(b for a,b in ranges)
    if low > high:
        return None
    result = []
    for line in log.splitlines():
        if not line.startswith("progress-clock "):
            continue
        _, uptime, done, total = line.split()
        raw = round(float(uptime)*100)
        n = raw*tick-origin
        item = dict(stamp_from_origin_ns=[n+low,n+high+tick], uptime_cs=raw, done_KiB=int(done))
        if result:
            elapsed = raw-result[-1]["uptime_cs"]
            delta = int(done)-result[-1]["done_KiB"]
            need(delta >= 0 and elapsed > 0, "progress order")
            item["interval_MiB_s"] = delta*100/(1024*elapsed)
        result.append(item)
    timings = {}
    for key, edge in (edges or {}).items():
        frame = edge["frame"]
        begin, end = edge["begin_ns"], edge["end_ns"]
        a,b = (round(frame[k]*100)*tick for k in ("uptime","uptime_end"))
        need(begin < end and b >= a, "edge order")
        before = [a+low-begin, a+high+tick-begin]
        after = [end-b-high-tick, end-b-low]
        need(before[1] >= 0 and after[1] >= 0, "observer and edge clock mismatch")
        timings[key] = dict(start_from_origin_ns=begin-origin, rpc_ns=end-begin,
                            begin_to_uptime_ns=before, uptime_span_cs=(b-a)//tick,
                            uptime_end_to_reply_ns=after)
    return dict(offset_width_ns=high-low, samples=result, active=timings)


def report(root, parent, child):
    sub = root/(root.name+"-smb")
    verify(root,parent)
    verify(sub,child)
    def read(path):
        return json.loads(path.read_bytes())
    rows = read(root/"census-rpc-timing.json")
    need([r["side"] for r in rows] in (["before"],["before","after"]), "RPC order")
    source = sub/"get.csv"
    if not source.exists():
        source = sub/"get-prefix.csv"
    with source.open() as f:
        delivery = list(csv.DictReader(f))
    if delivery:
        need(delivery[0]["event"] == "begin", "start boundary")
        start = int(delivery[0]["start_ns"])
        end = int(delivery[-1]["end_ns"]) if delivery[-1]["event"] == "end" else None
        need(rows[0]["after_ns"] <= start and (end is None or start < end), "overlap")
        need(len(rows)==1 or (end and end <= rows[-1]["before_ns"]), "POST overlap")
        origin = "GET.begin"
    else:
        need(len(rows)==1 and source.name=="get-prefix.csv", "no GET")
        start, end = rows[0]["before_ns"], None
        origin = "PRE.begin"
    events = read(sub/"transport.json")["events"]
    watchers = {key: [(x["host_send_ns"],x["host_reply_ns"],x["nas_uptime_cs"])
                      for x in events[key]["samples"]] for key in ("irq","health")}
    edges = {}
    for side in ("before","client-before","client-after","after"):
        path = sub/(side+"-active96.json")
        if path.exists():
            edges[side] = read(path)
            need(edges[side]["frame"] == read(path.with_suffix(".jsonl")), "clock frame")
    return dict(use="diagnostic only", parent_sha256=parent, child_sha256=child,
                origin=origin, get_ns=end-start if end else None, rpc=[clocks(r,start,watchers) for r in rows],
                progress=align(watchers,start,(root/"hooks.log").read_text(),edges))


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1]), *sys.argv[2:]), indent=2))
