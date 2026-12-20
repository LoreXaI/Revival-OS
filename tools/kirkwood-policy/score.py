"""Evaluate already-frozen actions. Metrics never feed into choose()."""
from collections import Counter
import csv
import json
from statistics import mean

from model import admissible, choose, cpu, winner
from pilot import FEATURES, PLAN, STAGES, digest, encode, grid, observation


def load(directory, split):
    rows = []
    with (directory / (split+".jsonl")).open() as f:
        for cfg in grid(split):
            row = json.loads(next(f))
            if row["cfg"] != cfg or row["pair_id"] != digest(cfg):
                raise ValueError("configuration or order changed")
            if row["source_kind"] != "simulated" or set(row["runs"]) != set(STAGES):
                raise ValueError("source kind or arms changed")
            if row["prefix_hash"] == row["trace_hash"] or row["features"] != observation(row["prefix"]):
                raise ValueError("invalid input window")
            x = row["features"]
            if x is not None and (set(x) != set(FEATURES) or any(type(v) is not int for v in x.values())):
                raise ValueError("unexpected features")
            if len({encode(r["demand"]) for r in row["runs"].values()}) != 1:
                raise ValueError("unequal demand")
            rows.append(row)
        if f.read().strip():
            raise ValueError("surplus rows")
    return rows


def hashes(rows):
    return {r[k] for r in rows for k in ("trace_hash","prefix_hash")}


def write(path, rows):
    with path.open("w") as f:
        output = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        output.writeheader()
        for row in rows:
            output.writerow({k: "NA" if v is None else round(v, 6) if isinstance(v,float) else v
                             for k,v in row.items()})


def summarize(rows, actions, fixed):
    n = len(rows)
    votes, abstain, errors = Counter(), Counter(), Counter()
    savings, gaps = [], []
    violation = new = impossible = pairs = 0
    worst_id = None
    worst = None
    unmet = Counter()
    delays = {k: [] for k in ("tx","rx","sata","app")}
    rates = {k: [] for k in delays}
    for r, (stage, reason) in zip(rows, actions, strict=True):
        if reason:
            abstain[reason] += 1
        best = winner(r)
        if not best:
            impossible += 1
        if not stage:
            continue
        votes[stage] += 1
        selected = r["runs"][stage]
        unmet.update(selected["unmet"])
        errors.update(selected["reasons"])
        if not admissible(r, stage):
            violation += 1
            new += int(admissible(r, fixed))
            continue
        for k in delays:
            if selected["p95_ns"][k] is not None:
                delays[k].append(selected["p95_ns"][k])
            rates[k].append(selected["service_per_s"][k])
        gaps.append(100*(cpu(r,stage)/cpu(r,best)-1))
        if admissible(r,fixed):
            pct = 100*(1-cpu(r,stage)/cpu(r,fixed))
            savings.append(pct)
            pairs += 1
            if worst is None or pct < worst:
                worst = pct
                worst_id = r["pair_id"]
    return dict(n=n, no_admissible=impossible, violations=violation, extra_violations=new,
                valid=len(gaps), equivalent_pairs=pairs, abstentions=sum(abstain.values()),
                prefix_abstentions=abstain["prefix"], tie_abstentions=abstain["tie"],
                choice_coverage_pct=100*(sum(votes.values())-sum(abstain.values()))/n,
                saved_pct=mean(savings) if savings else None, oracle_gap_pct=mean(gaps) if gaps else None,
                regressions=sum(v<0 for v in savings), worst_saved_pct=worst,
                worst_id=worst_id if worst is not None and worst < 0 else None,
                votes=encode(votes), reasons=encode(errors), unmet=encode(unmet),
                **{f"mean_p95_{k}_ns":mean(v) if v else None for k,v in delays.items()},
                **{f"mean_{k}_per_s":mean(v) if v else None for k,v in rates.items()})


def scores(model, rows):
    groups = {"all": rows}
    for r in rows:
        c = r["cfg"]
        for key in ("profile", "family", "mask_pct", "phase_ns", "condition"):
            groups.setdefault(key+"="+encode(c[key]), []).append(r)
    decisions = {}
    for r in rows:
        preds = choose(model, r["features"])
        preds["oracle"] = (winner(r), None)
        decisions[r["pair_id"]] = preds
    for group, subset in groups.items():
        for policy in next(iter(decisions.values())):
            actions = [decisions[r["pair_id"]][policy] for r in subset]
            yield {"split":rows[0]["cfg"]["split"], "group":group, "policy":policy,
                   **summarize(subset, actions, model["fixed"])}


def fraction(rows, count):
    """Nested stratified quarter-samples over the four fractional conditions."""
    def offset(c):
        return (PLAN["phase_ns"].index(c["phase_ns"]) +
                PLAN["costs"].index(c["profile"]) + PLAN["mask_pct"].index(c["mask_pct"]))
    return [r for r in rows if
            (PLAN["conditions"].index(r["cfg"]["condition"]) + offset(r["cfg"])) % 4 < count]
