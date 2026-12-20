"""Read-only census. Explicitly exclude both historical inputs from fitting."""
from collections import Counter, defaultdict
import csv
import hashlib
import itertools
import json

from pilot import PLAN, STAGES


def verify(directory, name, pin):
    manifest = json.loads((directory / "manifest.json").read_text())
    path = directory / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != pin or manifest["file_hashes"][name] != pin:
        raise ValueError(f"{name} digest differs from frozen protocol or manifest")
    return path, manifest


def census(directory):
    path, meta = verify(directory, "matrix.tsv", PLAN["matrix_sha256"])
    with path.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if len(rows) != 771 or len({r["run_id"] for r in rows}) != len(rows):
        raise ValueError("unexpected SIM-05 run count")
    pairs = defaultdict(list)
    families = Counter()
    for r in rows:
        key = tuple(r[k] for k in ("workload","phase_ns","seed","engine","profile","mask_pct",
                                   "mmio_ns","tail_ns","probe_ns","cpu_first"))
        pairs[key].append(r)
        families[r["workload"]] += 1
    complete = [p for p in pairs.values() if sorted(r["stage"] for r in p) == sorted(STAGES)]
    if len(complete) != len(pairs):
        raise ValueError("missing or duplicate SIM-05 stage")
    # Same external arrival sequence may occur under several workload labels.
    # Replay of the immutable profile generator does not execute the simulator.
    from profiles.sim05 import cases
    from pilot import digest

    by_trace = defaultdict(set)
    for c in cases():
        by_trace[digest(c.events)].add(c.workload)
    components = [{k} for k in families]
    for labels in by_trace.values():
        hits = [group for group in components if group & labels]
        if hits:
            components = [g for g in components if not g & labels] + [set.union(*hits)]
    # Truncation of an existing stream is also not a new independent family.
    for shared in ({"hidden","censored"}, {"nfs8","free","check"}, {"phase","admin"}):
        hits = [group for group in components if group & shared]
        if hits:
            components = [g for g in components if not g & shared] + [set.union(*hits)]
    return dict(source_kind="simulated", dataset=meta["dataset_id"], runs=len(rows),
                status=dict(Counter(r["status"] for r in rows)), by_workload=dict(families),
                complete=len(complete), all_success=sum(all(r["status"] == "success" for r in p)
                                                        for p in complete),
                unique_arrival_hashes=len(by_trace),
                conservative_groups=sorted(sorted(g) for g in components))


def sensitivity(directory):
    path, meta = verify(directory, "ethernet.jsonl", PLAN["sim06_sha256"])
    if meta["k5_commit"] != PLAN["sim05"] or meta["seeds"] != PLAN["sensitivity"]:
        raise ValueError("SIM-06 lineage mismatch")
    pairs = defaultdict(dict)
    for line in path.read_text().splitlines():
        r = json.loads(line)
        key = (r["phase_ns"], r["seed"], r["main_pct"], r["mask_pct"])
        if r["source_kind"] != "simulated" or r["stage"] in pairs[key]:
            raise ValueError("invalid SIM-06 arm")
        pairs[key][r["stage"]] = r
    expected = itertools.product((320000,400000,402000), PLAN["sensitivity"], (0,50,100), (0,50,100))
    if set(pairs) != set(expected):
        raise ValueError("incomplete SIM-06 factorial")
    report = []
    for (phase, seed, main, mask), arms in sorted(pairs.items()):
        if set(arms) != set(STAGES) or len({r["trace_hash"] for r in arms.values()}) != 1:
            raise ValueError("unmatched SIM-06 comparison")
        valid = all(r["status"] == "success" and not r["drops"] and r["sata_done"] == 24
                    and r["offered_tx"] == r["tx_descriptors"] == 756
                    and r["offered_rx"] == r["rx_processed"] == 480 for r in arms.values())
        costs = {s:r["cpu_ns"] for s,r in arms.items()}
        best = [s for s,n in costs.items() if n == min(costs.values())] if valid else []
        report.append(dict(phase_ns=phase, seed=seed, main_pct=main, mask_pct=mask,
                           pair_id=arms["c2"]["pair_id"], complete=valid, cpu_ns=costs,
                           best=best, c2_vs_r4_pct=100*(1-costs["c2"]/costs["r4"]) if valid else None))
    return report
