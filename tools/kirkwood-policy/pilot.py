"""Generate paired K6 open-loop traces. No training and no physical access."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kirkwood-sim"))

from core.lab import percentile
from core.timed import Timed

PLAN = json.loads((HERE / "split.json").read_text())
STAGES = ("r4", "c1", "c2")
SPLITS = ("train", "validation", "test")
PATTERNS = {
    "tx": [(48, 4)], "rx": [(4, 40)], "mixed": [(32, 24)],
    "tx-burst": [(96, 8), (8, 8)],
    "intermittent": [(88, 8), (0, 0), (8, 56), (24, 16)],
}
FEATURES = ("tx", "rx", "rx_permille", "irq_eth", "irq_sata",
            "polls", "max_holes", "alloc_errors")


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def demand(family, seed, phase, scale, disk):
    rng = random.Random(seed)
    pattern = PATTERNS[family]
    events = []
    for i in range(8):
        tx, rx = pattern[i % len(pattern)]
        if not (tx or rx):
            continue
        t = 500_000*i + rng.randrange(5000)
        events += [(t, "rx", rx*scale),
                   (t + phase + rng.randrange(5000), "tx", tx*scale),
                   (t + 251_000, "app", 128)]
        if disk:
            events += [(t + 20_000, "sata", 0), (t + 35_000, "sata", 1)]
    return sorted(events)


def grid(split):
    p = PLAN[split]
    for family, seeds, profile, phase, mask, condition in itertools.product(
            p["families"], p["seeds"], PLAN["costs"], PLAN["phase_ns"],
            PLAN["mask_pct"], PLAN["conditions"]):
        yield dict(split=split, family=family, seeds=seeds, profile=profile,
                   phase_ns=phase, mask_pct=mask, condition=condition)


def run(cfg, events, stage):
    _, holes, _, fail = cfg["condition"]
    m = Timed(stage, mask_pct=cfg["mask_pct"], holes=holes, profile=cfg["profile"])
    if fail:
        m.first_fault = {"fail_at": 1}
    m.run(events, PLAN["horizon_ns"])
    s = m.stats
    completed = {k: len(v) for k, v in m.delays.items()}
    demands = {k: sum(n if k in ("tx", "rx") else 1 for _, kind, n in events
                      if kind == k) for k in completed}
    unmet = {k: n-completed[k] for k, n in demands.items()}
    cpu = m.clock.now - s["cpu_idle_ns"]
    if min(unmet.values()) < 0 or sum(s["cpu_"+ctx+"_ns"]
                                      for ctx in ("irq","napi","task","deferred")) != cpu:
        raise ValueError("time or service conservation failed")
    why = []
    if m.status != "success":
        why.append(m.status)
    if s["drops"] or s["map_errors"]:
        why.append("integrity")
    if any(unmet.values()) or m.mac.holes:
        why.append("incomplete")
    rates = {k: n*10**9/PLAN["horizon_ns"] for k, n in completed.items()}
    return dict(status=m.status, reasons=why, cpu_ns=cpu, demand=demands, unmet=unmet,
                service_per_s=rates, completed=completed, coverage_ns=m.clock.now,
                drops=s["drops"], map_errors=s["map_errors"], holes=m.mac.holes,
                p95_ns={k: percentile(v) for k,v in m.delays.items()},
                missing_reason={k:"no completed service" for k,v in m.delays.items() if not v},
                irq_eth=s["irq_eth"], irq_sata=s["irq_sata"], polls=s["polls"],
                alloc_errors=s["alloc_errors"],
                max_holes=max((d["state"]["holes"] for d in m.decisions), default=0))


def observation(prefix):
    counts = prefix["completed"]
    total = counts["tx"] + counts["rx"]
    if prefix["reasons"] or not total:
        return None
    return dict(tx=counts["tx"], rx=counts["rx"], rx_permille=1000*counts["rx"]//total,
                **{k:prefix[k] for k in FEATURES[3:]})


def simulate(cfg):
    scale, _, disk, _ = cfg["condition"]
    prefix, future = [demand(cfg["family"], seed, cfg["phase_ns"], scale, disk)
                      for seed in cfg["seeds"]]
    if prefix == future:
        raise ValueError("profiling trace reused")
    profile = run(cfg, prefix, "c2")
    x = observation(profile)
    runs = {stage: run(cfg, future, stage) for stage in STAGES}
    ref = runs["c2"]
    if ref["reasons"]:
        for r in runs.values():
            r["reasons"].append("missing_reference")
    else:
        for r in runs.values():
            if r["reasons"]:
                continue
            for k, t in ref["p95_ns"].items():
                if t is not None and 10*r["p95_ns"][k] > max(11*t, 10*(t+10000)):
                    r["reasons"].append("late_"+k)
    return dict(pair_id=digest(cfg), source_kind="simulated", cfg=cfg,
                prefix_hash=digest(prefix), trace_hash=digest(future),
                prefix=profile, features=x, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("split", choices=SPLITS)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / (args.split + ".jsonl")
    temp = target.with_suffix(".partial")
    with temp.open("w") as f:
        for cfg in grid(args.split):
            print(encode(simulate(cfg)), file=f)
    temp.replace(target)


if __name__ == "__main__":
    main()
