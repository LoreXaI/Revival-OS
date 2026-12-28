# SPDX-License-Identifier: GPL-3.0-or-later
"""PHY-01, immutable solo-03. Open-loop counterexamples, no device access."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

from .monitor96 import require, sub, uint
from .resume import HISTORY
from .transfer import read

BASE = Path(__file__).resolve().parents[3] / "docs/evidence/v1.91-rc1/sata-mv"
SOLO = "b8f265fee7103bf78e585ea73bbbc729373098d94e9ab846031d8cd17aaeec11"
DELTAS = "3b88bcd87a1dde25f36d8c9b3eaf1a28f24a7d154cea088347e31957e0839e55"
RAW = "9656db77d91337e39f5c4079f4d065847691871c70ba8fea572f718de72e0dd7"


def extract(folder):
    """Only non-identifying increments leave the private archive."""
    from .native96 import replay
    solo = read(HISTORY / "resume-v1/solo.json", SOLO)
    original = replay(folder, solo["manifest_sha256"], solo["gate_sha256"])
    require(original["primary_metrics_complete"] and
            original["intervals"] == solo["intervals"], "different check")
    raw = (folder/"check.jsonl").read_bytes()
    require(sha256(raw).hexdigest() == RAW, "raw")
    counts = [json.loads(row)["irq"]["storage"] for row in raw.splitlines()]
    return dict(raw_sha256=RAW, storage_irq_deltas=[sub(a,b) for a,b in zip(counts, counts[1:])])


def arrivals(rows, gap):
    """Retain the per-member bin counts. Pair by construction only."""
    events = []
    for r in rows:
        a, b = r["reads"]
        n = a+b if gap is None else max(a,b)
        width = r["end_us"] - r["start_us"]
        require(width//n > 2*(gap or 0), "pair spacing")
        for i in range(n):
            t = r["start_us"] + (2*i+1)*width//(2*n)
            events.append(t)
            if gap is not None and i < min(a,b):
                events.append(t+gap)
    return events


def study():
    # Keep the original SATA model and its timer-wins-ties rule.
    path = sys.path[:]
    old = sys.modules.pop("replay", None)
    try:
        return runpy.run_path(str(BASE/"performance/study.py"))
    finally:
        sys.path[:] = path
        sys.modules.pop("replay", None)
        if old is not None:
            sys.modules["replay"] = old


def assess(source):
    raw = read(HISTORY / "resume-v1/solo.json", SOLO)
    arm = raw["solo"]
    irq = source["storage_irq_deltas"]
    require(source["raw_sha256"] == RAW and len(irq) == 8 and all(map(uint, irq)) and
            sum(irq) == arm["irq_groups"]["storage"], "storage counters")
    rows = []
    for entry, count in zip(raw["intervals"], irq, strict=True):
        reads = [m["read_ios"] for m in entry["members"]]
        rows.append(dict(start_us=round(entry["start_s"]*1e6), end_us=round(entry["end_s"]*1e6),
                         reads=reads, storage_irq=count, difference=sum(reads)-count))
    n = sum(sum(x["reads"]) for x in rows)
    duration = round(arm["span_s"]*1e6)
    require(n == sum(m["read_ios"] for m in arm["members"]) and
            rows[-1]["end_us"] == duration, "bounds")
    old = study()
    contrasts = []
    for gap in (None, 25, 50, 75, 100, 150, 250):
        times = arrivals(rows, gap)
        require(len(times) == n, "dose")
        for label, (threshold, timer) in old["PROFILES"].items():
            batches, waits = old["simulate"](times, threshold, timer)
            saved = n-batches
            contrasts.append(dict(pair_gap_us=gap, profile=label, count=threshold,
                timer_us=timer, notifications=batches, saved_vs_synthetic_A=saved,
                p99_added_us=old["percentiles"]("wait",waits,"us")["wait_p99_us"],
                mean_added_us=round(sum(waits)/n,3),
                us_per_saved_for_1pp=round(duration/100/saved,3) if saved else None))
    with (BASE/"sim/comparisons.tsv").open() as f:
        previous = list(csv.DictReader(f, delimiter="\t"))
    history = {}
    for route in ("pcie", "soc"):
        selected = [x for x in previous if x["route"] == route]
        fewer = [x for x in selected if int(x["fewer_actions"])]
        history[route] = dict(total=len(selected), fewer=len(fewer),
                              also_worse_p99=sum(int(x["p99_worse"]) for x in fewer))
    # Conditional algebra only, not a reconstruction of completions.
    costs = [dict(assumed_fraction=f, us_per_saved_for_1pp=round(duration/100/sum(irq)/f,3),
                  pp_if_5us_net=round(sum(irq)*f*5*100/duration,4)) for f in (.1,.25,.5,.75)]
    return dict(schema="phy01-sata-96-v1", source_sha256=SOLO, intervals=rows,
                physical=dict(member_reads=n, storage_irq=sum(irq), duration_us=duration,
                              storage_irq_s=round(sum(irq)*1e6/duration,3),
                              irq_per_read=round(sum(irq)/n,7)),
                simulated_previous=history, synthetic=contrasts, sensitivity_only=costs,
                limits=["Times, tag geometry and IRQ ownership are not measured by these deltas.",
                        "Null spacing means evenly spaced. Each read is one ideal arrival.",
                        "Model A has one notification per arrival. No replay of actual hardware."])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--extract", type=Path, help="sealed private solo-03 directory")
    args = cli.parse_args()
    result = extract(args.extract) if args.extract else assess(
        read(HISTORY/"sata-v1/deltas.json", DELTAS))
    print(json.dumps(result, indent=2, sort_keys=True))
