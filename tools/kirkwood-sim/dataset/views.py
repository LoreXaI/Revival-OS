"""Paired comparisons and independent static vs local views. No fitting."""

from collections import defaultdict
import csv
from io import StringIO

from .rules import canonical_id, digest, indexed, grouped, unique

# Minimize CPU and latency, maximize throughput and fairness.
OBJECTIVES = {"cpu_ns": -1, "latency_ns": -1, "throughput_Bps": 1, "fairness": 1}


def unit(name):
    if "_bytes_" in name:
        return "B"
    for suffix, value in (("ms_MiB", "ms/MiB"), ("Bps", "B/s"), ("bytes", "B"),
                          ("ns", "ns"), ("us", "us"), ("ms", "ms"), ("MiB", "MiB"),
                          ("pct", "%"), ("kib", "KiB"), ("per_s", "1/s"), ("fraction", "1"),
                          ("sectors", "512 B"), ("ratio", "1"), ("fairness", "1")):
        if name == suffix or name.endswith("_" + suffix):
            return value
    return "count"


def units(data):
    measures = {key: unit(key) for window in data["windows"]
                for group in ("metrics", "denominators", "raw_deltas") for key in window[group]}
    return {"clock": "ns", "coalescing": "us", "useful_bytes": "B", "cpu_ns": "ns",
            "delay_histogram": "ns", "sample_counts": "count", "measurements": measures}


def exclusion(run, outcome, metrics):
    if run["status"] != "success":
        return run["status"]
    if outcome["integrity"] is not True:
        return "integrity_failed" if outcome["integrity"] is False else "unknown_integrity"
    if outcome["progress"] is not True:
        return "no_progress" if outcome["progress"] is False else "unknown_progress"
    if outcome["censored"] is not False:
        return "censored_or_unknown"
    if any(metrics.get(k) is None for k in OBJECTIVES):
        return "missing_objective"
    return None


def alternatives(data):
    """Match exact inputs, estimate spread separately over repetitions of each treatment."""
    scenarios = indexed(data["scenarios"], "scenario_id")
    configs = indexed(data["configs"], "config_id")
    windows = grouped(data["windows"])
    outcomes = unique((r["run_id"], r) for r in data["outcomes"] if r["decision_id"] is None)
    pairs = defaultdict(list)
    replicates = defaultdict(lambda: defaultdict(list))
    for run in data["runs"]:
        rid = run["run_id"]
        scenario = scenarios[run["scenario_id"]]
        group = digest([canonical_id(scenario, "scenario_id", "trace_hash", "seed"),
                        canonical_id(run, "scenario_id", "run_id", "replica", "pair_id",
                                     "coverage_ns", "status", "stop_reason", "failure_origin")])
        # Do not silently aggregate unequal or overlapping samples.
        metrics = windows[rid][0]["metrics"] if len(windows[rid]) == 1 else {}
        outcome = outcomes[rid]
        reason = exclusion(run, outcome, metrics)
        row = dict(run=run, config=configs[run["config_id"]], windows=windows[rid],
                   outcome=outcome, metrics=metrics, excluded=reason, spread_group=group)
        pairs[run["pair_id"]].append(row)
        if not reason:
            for name, value in metrics.items():
                if value is not None:
                    replicates[group][name].append(value)
    for members in pairs.values():
        for row in members:
            group = replicates[row.pop("spread_group")]
            row["spread"] = {k: max(v) - min(v) for k, v in group.items() if len(v) > 1}
        yield sorted(members, key=lambda row: (row["config"]["driver_stage"].lower() != "r4",
                                               row["config"]["driver_stage"], row["run"]["run_id"]))


def variability(a, b, name):
    if name in a["spread"] and name in b["spread"]:
        return a["spread"][name] + b["spread"][name]
    return None


def dominates(a, b, robust=False):
    """Strict Pareto dominance, optionally requiring evidence beyond replica ranges."""
    better = False
    for name, direction in OBJECTIVES.items():
        gain = direction * (a["metrics"][name] - b["metrics"][name])
        if gain < 0:
            return False
        noise = variability(a, b, name)
        better |= gain > 0 and (not robust or (noise is not None and gain > noise))
    return better


def static_rows(data):
    for members in alternatives(data):
        eligible = [r for r in members if not r["excluded"]]
        for row in members:
            if row["excluded"]:
                row.update(pareto=None, verdict="exclude")
            else:
                others = [r for r in eligible if r is not row]
                frontier = not any(dominates(r, row) for r in others)
                if not others:
                    verdict = "abstain"
                elif any(dominates(r, row, True) for r in others):
                    verdict = "dominated"
                elif all(dominates(row, r, True) for r in others):
                    verdict = "preferred"
                elif all(row["metrics"][k] == r["metrics"][k] for r in others for k in OBJECTIVES):
                    verdict = "tie"
                else:
                    verdict = "abstain"
                row.update(pareto=frontier, verdict=verdict)
            yield row


def local_rows(data):
    runs = indexed(data["runs"], "run_id")
    outcomes = {(r["run_id"], r["decision_id"]): r for r in data["outcomes"]}
    for decision in data["decisions"]:
        rid, did = decision["run_id"], decision["decision_id"]
        run = runs[rid]
        # Never join global window totals as a label for an individual callback.
        yield dict(features=decision["observable_state"], actions=decision["available_actions"],
                   action=decision["selected_action"], label=outcomes[rid, did],
                   provenance=dict(split=run["split"], run_id=rid, pair_id=run["pair_id"],
                                   decision_id=did, status=run["status"],
                                   policy_id=decision["policy_id"], time_ns=decision["time_ns"],
                                   window_id=decision["outcome_window_id"]))


def comparisons(data):
    buf = StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(("pair_id", "reference", "candidate", "metric", "a", "b", "delta",
                     "unit", "variability", "valid", "reason"))
    for members in alternatives(data):
        a = members[0]
        for b in members[1:]:
            names = set(OBJECTIVES) | a["metrics"].keys() | b["metrics"].keys()
            for name in sorted(names):
                x, y = a["metrics"].get(name), b["metrics"].get(name)
                delta = y - x if None not in (x, y) else None
                spread = variability(a, b, name)
                reason = a["excluded"] or b["excluded"] or ("missing" if delta is None else None)
                if reason:
                    note = reason
                elif delta == 0:
                    note = "tie"
                elif spread is None or abs(delta) <= spread:
                    note = "abstain"
                else:
                    note = "outside_range"
                writer.writerow((a["run"]["pair_id"], a["run"]["run_id"], b["run"]["run_id"],
                                 name, x, y, delta, unit(name), spread, int(not reason), note))
    return buf.getvalue().encode()
