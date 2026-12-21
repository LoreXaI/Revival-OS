"""X0D XOR3 with one resident reader. All clocks relative to the reader start."""
from itertools import accumulate
from statistics import median

M = 10**6
UNIT = 131072


def require(ok, label):
    if not ok:
        raise ValueError(label)


def segment(times, a, b):
    """Charge work to completion, including carry-in. Gaps include preemption."""
    require(0 <= a < b <= times[-1], "incomplete coverage")
    gaps = [y-x for x, y in zip(times, times[1:]) if a < y <= b]
    n = len(gaps)
    require(not n or min(gaps) > 0, "backwards completion")
    return dict(n=n, B=n*UNIT, Bps=n*UNIT*10**9//(b-a),
                inside=sum(a <= x < y <= b for x, y in zip(times, times[1:])),
                p95=sorted(gaps)[(95*n-1)//100] if n else None, worst=max(gaps, default=None))


def measure(x, i):
    k, r = x["xor"], x["reader"]
    size = (16384, 262144)[(i//3) % 2]
    arm = ("cpu", "qd1", "qd2")[(i%3 + i//6) % 3]
    reps = 16777216//size
    n = 0 if arm == "cpu" else reps
    depth = 2 if arm == "qd2" else 1
    require(x["id"] == f"mem03-ready-{i+1:02}" and k["seq"] == i+1, "order")
    require(k["size_B"] == size and k["op"] == "xor3" and k["slots"] == 8
            and k["mode"] == ("dma0" if n else "cpu") and k["depth"] == depth
            and k["channel"] == ("dma0chan0" if n else "none")
            and k["logical_B"] == 16777216 and k["pattern"] == "reuse8"
            and k["src_offset"] == k["dst_offset"] == 0, "geometry")
    require(k["verified"] and not k["error"] and not k["held"]
            and k["issued"] == k["callbacks"] == n and k["maps"] == k["unmaps"] == 4*n
            and k["reps"] == k["checked"] == k["completed"] == reps, "incomplete XOR")
    hist = k["pending_at_last_return"]
    require(len(hist) == 9 and all(type(v) is int and v >= 0 for v in hist)
            and not any(hist[depth+1:]) and sum(hist) == k["waves"] == n//depth, "pending")
    gaps = r["gaps_ns"]
    require(r["verified"] and r["request_B"] == UNIT and r["resident_B"] == 8388608
            and len(gaps) == r["units"] and all(type(g) is int and g > 0 for g in gaps), "reader")
    times = list(accumulate(gaps, initial=0))
    a, b = k["start_ns"], k["end_ns"]
    pre, post = r["sample_start_ns"], r["sample_end_ns"]
    require(times[-1] == r["end_ns"] >= 2200*M and pre <= r["issue_ns"] <= a < b
            <= r["stopped_ns"] <= post, "clock order")
    parts = dict(pre=(pre-150*M, pre), post=(post, post+150*M), during=(a, b),
                 common=(a, a+50*M), horizon=(a, a+500*M), second=(a, a+1000*M))
    spans = {name: segment(times, *interval) for name, interval in parts.items()}
    h = spans["horizon"]
    ticks = x["ticks"]
    require(len(ticks) >= 8 and min(ticks[:8]) >= 0, "system ticks")
    return dict(id=x["id"], arm=arm, replica=i//6+1, size_B=size, spans=spans,
                reader_bytes_H=h["B"], p95_gap_H_ns=h["p95"], reader_B_common=spans["common"]["B"],
                p95_gap_xor_ns=spans["during"]["p95"], completed_1s=spans["second"]["n"],
                waves_both=hist[2], both_pending_ns=k["qd2_pending_ns"], xor_wall_ns=b-a,
                preamble_ns=a-r["issue_ns"], tail_ns=r["stopped_ns"]-b, outer_ns=post-pre,
                busy_ticks=sum(ticks[j] for j in (0, 1, 2, 5, 6)), idle_ticks=ticks[3],
                writer_ns=k["writer_ns"], irq=x["irq"], majflt=r["majflt"])


def compare(q, c):
    issues = []
    for row in (q, c):
        if row["xor_wall_ns"] > 500*M:
            issues.append("parity-after-horizon")
        if row["spans"]["horizon"]["n"] < 20 or not row["spans"]["during"]["inside"] or row["majflt"]:
            issues.append("reader-coverage")
    if not q["waves_both"] or not q["both_pending_ns"]:
        issues.append("pending-depth")
    if 10*q["xor_wall_ns"] > 11*c["xor_wall_ns"]:
        issues.append("parity-duration")
    base, now = c["p95_gap_H_ns"], q["p95_gap_H_ns"]
    if base is None or now is None or now-base > max(M, base//10):
        issues.append("p95")
    gain = q["reader_bytes_H"]-c["reader_bytes_H"]
    if gain <= 0:
        issues.append("progress")
    return dict(control=c["id"], test=q["id"], gain_B=gain,
                gain_pct=100*gain/c["reader_bytes_H"] if c["reader_bytes_H"] else None,
                p95_delta_ns=now-base if None not in (base, now) else None,
                parity_delta_ns=q["xor_wall_ns"]-c["xor_wall_ns"], issues=issues)


def report(samples):
    require(len(samples) == 18, "matrix")
    rows = [measure(x, i) for i, x in enumerate(samples)]
    groups = []
    for size in (16384, 262144):
        for arm in ("cpu", "qd1"):
            ref = [x for x in rows if x["size_B"] == size and x["arm"] == arm]
            test = [x for x in rows if x["size_B"] == size and x["arm"] == "qd2"]
            pairs = [compare(q, c) for q, c in zip(test, ref, strict=True)]
            values = [p["gain_pct"] for p in pairs]
            gain = median(values) if None not in values else None
            groups.append(dict(size_B=size, reference=arm, pairs=pairs, median_pct=gain,
                               passed=gain is not None and gain >= 5 and not any(p["issues"] for p in pairs)))
    return dict(rows=rows, groups=groups, schema="mem03-md-observed-v1", source_kind="physical",
                profile="X0D", fit_allowed=False)


def first_depth(report):
    """Post-hoc decomposition only. Neither arm is the kernel MD path."""
    comparisons = []
    for size in (16384, 262144):
        pairs = []
        for rep in (1, 2, 3):
            block = {x["arm"]: x for x in report["rows"]
                     if (x["size_B"], x["replica"]) == (size, rep)}
            c, q = block["cpu"], block["qd1"]
            require(c["reader_bytes_H"] and c["p95_gap_H_ns"] and q["p95_gap_H_ns"], "coverage")
            d = q["reader_bytes_H"]-c["reader_bytes_H"]
            pairs.append(dict(test=q["id"], control=c["id"], gain_B=d,
                              gain_pct=100*d/c["reader_bytes_H"],
                              p95_delta_ns=q["p95_gap_H_ns"]-c["p95_gap_H_ns"],
                              parity_delta_ns=q["xor_wall_ns"]-c["xor_wall_ns"]))
        comparisons.append(dict(size_B=size, pairs=pairs, median_pct=median(p["gain_pct"] for p in pairs)))
    return dict(control="scalar-u32", test="DMAengine QD1", decision_eligible=False,
                fit_allowed=False, groups=comparisons)
