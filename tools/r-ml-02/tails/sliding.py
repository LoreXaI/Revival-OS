"""Exploratory sliding p95 and check progress. Only read the published extracts."""
from bisect import bisect_left
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import mean
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evaluate
import latency
from evaluate import check, sha

WIDTHS = (1, 8, 16)
MS = 1_000_000


def sliding(samples, width):
    """Nearest rank on all overlapping windows, including gaps between reads."""
    times = sorted(at + dt - samples[i][0]
                   for i, (at, dt) in enumerate(samples[width - 1:]))
    return times[(95 * len(times) + 99) // 100 - 1] / MS


def phases(boots, rows):
    iterator = iter(rows)
    for b in boots:
        records = b["points"] if "points" in b else b["records"]
        ix = [i for i, r in enumerate(records) if r[0] == "POINT"] + [len(records)]
        for i, j in zip(ix, ix[1:]):
            r = next(iterator)
            check(b["name"] == "-".join(r[k] for k in ("panel", "tag", "order"))
                  and records[i][1] == r["label"], "phase")
            block = records[i:j]
            samples = [(int(t), int(d)) for rec in block if rec[0] == "LAT"
                       for t, d in zip(rec[2::2], rec[3::2], strict=True)]
            yield r, samples, block
    check(next(iterator, None) is None, "rows")


def identity(r):
    return [r[k] for k in ("panel", "tag", "order", "label")]


def reduce_samples(folder):
    gate = folder / "gate.json"
    pause = folder / "pause-samples.json.gz"
    g = json.loads(gate.read_bytes())
    p = json.loads(gzip.decompress(pause.read_bytes()))
    result = {"sha256": {f.name: sha(f) for f in (gate, pause)},
              "width_reads": WIDTHS, "read_KiB": 128, "threshold_ms": 10,
              "panels": [], "comparisons": [], "long_ge10": [], "trace_ge10": []}
    sessions = list(phases(g, evaluate.reduce(g, ("gate",))))
    sessions.extend(phases(p, latency.report(p)["rows"]))
    groups = {}
    exposure = result["trace_at_read_start"] = {
        key: dict(total=0, ge10=0) for key in ("positive_multiple64_inflight", "others")
    }
    for r, samples, block in sessions:
        panel, tag, order, label = identity(r)
        check(sliding(samples, 1) == r["p95"], "single")
        traced = "detail" in r
        check(len(samples) == (256 if traced else 1024), "dose")
        if traced:
            base, = [int(x[1]) for x in block if x[0] == "SPAN"]
            # Separate cumulative counters. PAIR has no common request identifier.
            issued = [int(x[1]) for x in block if x[0] == "PAIR"]
            done = [int(x[2]) for x in block if x[0] == "PAIR"]
            slow = {s["index"]: s for s in r["detail"]["slow"]}
        else:
            group = groups.setdefault((panel, tag), {})
            check((order, label) not in group, "duplicate")
            group[order, label] = (r, [sliding(samples, w) for w in WIDTHS])
        for i, (at, dt) in enumerate(samples):
            if traced:
                sent = bisect_left(issued, base + at)
                completed = bisect_left(done, base + at)
                key = ("positive_multiple64_inflight"
                       if completed > 0 and completed % 64 == 0 and sent > completed else "others")
                exposure[key]["total"] += 1
                exposure[key]["ge10"] += int(dt >= 10 * MS)
            if dt < 10 * MS:
                continue
            rec = dict(case=identity(r), index=i, at_ms=at / MS, duration_ms=dt / MS)
            if traced:
                rec.update(issue_before=sent, done_before=completed)
                if panel == "dispatch":
                    rec.update(driver_ms=slow[i]["driver"] / MS,
                               idle_in_driver_ms=slow[i]["idle_in_driver"] / MS)
                result["trace_ge10"].append(rec)
            else:
                position = at / 1e9 * r["rate"]
                boundary = 4 * round(position / 4)
                rec.update(estimate_MiB=position, nearest_MiB=boundary,
                           error_MiB=position - boundary)
                result["long_ge10"].append(rec)
    for (panel, tag), cases in groups.items():
        check(len(cases) == 8, "orders")
        lat = list(zip(*(x for _, x in cases.values()), strict=True))
        events = [e for e in result["long_ge10"] if e["case"][:2] == [panel, tag]]
        result["panels"].append(dict(
            panel=panel, tag=tag, mean_p95_ms=list(map(mean, lat)),
            mean_MiB_s=mean(r["rate"] for r, _ in cases.values()),
            mean_cpu_ms_MiB=mean(r["cpu_ms_MiB"] for r, _ in cases.values()),
            events_ge10=len(events), nearest_MiB=Counter(e["nearest_MiB"] for e in events),
            max_abs_error_MiB=max((abs(e["error_MiB"]) for e in events), default=None)))
    for a, b, tag in (("gate", "headroom", "C4"), ("gate", "headroom", "LDMIA"),
                      ("again", "verify", "LDMIA")):
        before, after = groups[a, tag], groups[b, tag]
        check(before.keys() == after.keys(), "pairing")
        pairs = [(before[k], after[k]) for k in before]
        matched = [pair for pair in pairs if all(
            abs(pair[1][0][key] / pair[0][0][key] - 1) <= 0.03 + 1e-12
            for key in ("rate", "overlap_rate"))]
        def compare(cases):
            return dict(n=len(cases), lower=[sum(y[i] < x[i] for (_, x), (_, y) in cases)
                                             for i in range(len(WIDTHS))],
                        higher=[sum(y[i] > x[i] for (_, x), (_, y) in cases)
                                for i in range(len(WIDTHS))])
        result["comparisons"].append(dict(before=a, after=b, tag=tag,
                                          all=compare(pairs), rate3pct=compare(matched)))
    return result


if __name__ == "__main__":
    print(json.dumps(reduce_samples(Path(sys.argv[1])), indent=2, allow_nan=False))
