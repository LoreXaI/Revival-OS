"""Descriptive recovery audit. No guest, no policy selection."""
from pathlib import Path
import json
import re
import sys
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evaluate as e
import timeline
from evaluate import check, sha

FILES = ("samples", "gate", "trace", "safety-samples", "safety")
MS = 1_000_000
FLAGS = r"I/O error, dev|rescheduling sector|corrected|read error|re-read|bad block|degraded|faulty"


def blocks(records):
    starts = [i for i, x in enumerate(records) if x[0] == "POINT"]
    for i, j in zip(starts, starts[1:] + [len(records)]):
        yield records[i:j]


def nums(block, key):
    return [list(map(int, x[1:])) for x in block if x[0] == key]


def durations(block):
    return [(t, d) for a in nums(block, "LAT") for t, d in zip(a[1::2], a[2::2], strict=True)]


def member(block, key):
    start, end = nums(block, key)
    d = [y-x for x, y in zip(start, end, strict=True)]
    q, rem = divmod(d[2]-e.SECTORS, 256)
    check(q >= 0 and not rem and len(d) == 17, "nonwhole member read dose")
    check(d[0]+d[1] == 1023+q, "member read count")
    check(start[8] == end[8] == 0 and d[11:15] == [0]*4, "in flight or discard")
    check(d[4:7] == [17, 0, 17] and d[15] == 17, "write or flush count")
    return dict(read_ios=d[0], read_merges=d[1], read_sectors=d[2],
                payload_128KiB_equiv=q, read_input_delta=d[0]+d[1]-1023-q,
                write_ios=d[4], write_sectors=d[6], flush_ios=d[15])


def phase(block, r):
    seq = durations(block)
    n = len(seq)
    gates, = nums(block, "GATES")
    check(gates[8] == n and not any(gates[i] for i in [9, 16, 26]), "ordinary paths")
    data = {dev: member(block, k) for k, dev in zip("BC", ("sdb", "sdc"))}
    check(sum(v["payload_128KiB_equiv"] for v in data.values()) == n, "app dose")
    result = {k: r[k] for k in ("panel", "tag", "order", "label", "limit", "job")}
    result.update(members=data, deliveries=n, array_read_entries=gates[8],
                  read_sector_delta=sum(m["read_sectors"] for m in data.values())-2*e.SECTORS-256*n)
    if n:
        i = r["worst"]
        t, d = seq[i]
        other = [dt for j, (_, dt) in enumerate(seq) if i != j and i % 64 == j % 64]
        result.update(index=i, offset_KiB=i%64*128, pass_index=i//64,
                      start_ms=t/MS, maximum_ms=d/MS, same_offset_other_reads=len(other),
                      same_offset_other_max_ms=max(other)/MS if other else None,
                      same_offset_other_median_ms=median(other)/MS if other else None,
                      same_offset_other_gt5ms=sum(v > 5*MS for v in other))
    return result


def untraced(data):
    rows = []
    for key, panels in [("samples", e.PANELS), ("gate", ("gate",))]:
        boots = data[key]
        it = (part for boot in boots for part in blocks(boot["points"]))
        rows.extend(phase(b, r) for b, r in zip(it, e.reduce(boots, panels), strict=True))
    return rows


def traced(boots):
    rows = []
    it = (part for boot in boots for part in blocks(boot["records"]))
    for b, r in zip(it, timeline.analyse(boots), strict=True):
        base = nums(b, "SPAN")[0][0]
        events = [(t-base, k, v) for t, k, v in nums(b, "E") if k in (14, 15, 60, 61)]
        seq = durations(b)
        check(len(events) == 5*len(seq) == 320, "event count")
        gaps, pending = [], []
        for i, (start, dt) in enumerate(seq):
            group = events[i*5:i*5+5]
            check([(k, v) for t, k, v in group] ==
                  [(14, 131072), (15, 0), (15, 0), (60, 1), (61, 0)], "completion signature")
            times = [t-start for t, k, v in group]
            check(times == sorted(times) and 0 <= times[0] and times[-1] <= dt, "bracket")
            gaps.append(times[2]-times[1])
            pending.append(times[4]-times[3])
            if i == r["phase"]["worst"]:
                worst = dict(index=i, verified_ns=dt, relative_ns=times)
        rows.append(dict(tag=r["tag"], label=r["profile"], deliveries=len(seq),
                         E14=len(seq), E15=2*len(seq), E60=len(seq), E61=len(seq),
                         E15_gap_max_ns=max(gaps), E60_to_E61_max_ns=max(pending), worst=worst))
    return rows


def controls(data):
    rows = []
    for b in data["safety-samples"]:
        key = Path(b["session"]).name
        if "-fault" not in key:
            continue
        first, second = data["safety"][key]["phases"]
        (disk, sector, segments), = b["read_errors"]
        check(first["name"] == "error" and second["name"] == "retry" and
              first["mismatch_sectors"] == segments*8 and not first["differing_pages"] and
              not second["mismatch_sectors"], "positive control")
        rows.append(dict(session=key, disk=disk, sector=sector, phys_seg=segments,
                         mismatch_sectors=first["mismatch_sectors"],
                         differing_pages=first["differing_pages"], next_check_mismatch=0))
    check(len(rows) == 6, "fault controls")
    return rows


def raw(data, folder):
    for k, boots in [("samples", e.collect(folder)), ("gate", e.collect(folder, ("gate",))),
                     ("trace", timeline.collect(folder))]:
        check(data[k] == boots, "private extraction")
        for b in boots:
            name = b.get("name", "trace-"+b["meta"]["tag"]+"-start")
            check(not re.search(FLAGS, (folder/name/"console").read_text(), re.I), "error marker")


def audit(path, private=None):
    files = {f:path/(f+".json") for f in FILES}
    data = {f:json.loads(p.read_text()) for f, p in files.items()}
    if private:
        raw(data, private)
    rows = untraced(data)
    details = traced(data["trace"])
    repeated = [r for r in rows if r["deliveries"] == 1024]
    summary = dict(phases=len(rows), deliveries=sum(r["deliveries"] for r in rows),
                   repeated_phases=len(repeated),
                   same_offset_also_gt5ms=sum(bool(r["same_offset_other_gt5ms"]) for r in repeated),
                   same_offset_also_ge10ms=sum(r["same_offset_other_max_ms"] >= 10 for r in repeated),
                   traced_deliveries=sum(r["deliveries"] for r in details))
    return dict(sha256={p.name:sha(p) for p in files.values()}, summary=summary, phases=rows,
                traced=details, injected=controls(data))


if __name__ == "__main__":
    print(json.dumps(audit(*map(Path,sys.argv[1:])), indent=2, sort_keys=True))
