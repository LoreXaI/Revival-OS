# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check raw xor-lab-v3-count rows of the short plan. No device I/O."""
import argparse
import json
from pathlib import Path
from statistics import median

from mem03.probe.plan import reduced


def check(ok, label):
    if not ok:
        raise ValueError(label)


def validate(rows):
    check(type(rows) is list, "records")
    plan = reduced()["cases"]
    check(len(rows) in (12, len(plan)), "need pilot or pilot + matrix")
    prev = 0
    for seq, (r, case) in enumerate(zip(rows, plan), 1):
        mode, op, size, reps, _, _, depth = case["command"].split()
        size, n, q = map(int, (size, reps, depth))
        dma = mode == "dma0"
        maps = n * (2 if op == "copy" else 4) if dma else 0
        waves = n//q if dma else 0
        checks = dict(schema="xor-lab-v3-count", seq=seq, sealed=False,
                      held=False, verified=True, error=0, mode=mode, op=op,
                      owner="f1060800.xor" if dma else "none",
                      channel="dma0chan0" if dma else "none",
                      size_B=size, depth=q, reps=n, slots=8, pattern="reuse8",
                      stride_B=size+192, logical_B=size*n, mapped_B=(size+192)*maps,
                      src_offset=0, dst_offset=0, issued=n if dma else 0,
                      callbacks=n if dma else 0, completed=n, checked=n,
                      maps=maps, unmaps=maps, waves=waves)
        for k, v in checks.items():
            check(type(r.get(k)) is type(v) and r[k] == v, (case["id"], k))
        bins = r["pending_at_last_return"]
        times = [r[k] for k in ("map_ns","prep_ns","submit_ns","drain_ns","unmap_ns")]
        waits, both = r["submit_to_cb_ns"], r["qd2_pending_ns"]
        peak, early = r["peak_pending_at_return"], r["early_waves"]
        check(type(bins) is list and len(bins) == 9 and all(type(x) is int and 0 <= x < 2**64 for x in
              [*bins, *times, waits, both, peak, early, r["start_ns"], r["end_ns"],
               r["writer_ns"], r["nvcsw"], r["nivcsw"]]), "counter")
        check(prev < r["start_ns"] < r["end_ns"], "sequence")
        prev = r["end_ns"]
        wall = prev-r["start_ns"]
        check(sum(bins) == waves and not any(bins[q+1:]) and peak <= q
              and (peak == 2) == bool(bins[2]) == bool(both)
              and (peak > 0 or bins[0] == waves)
              and (q == 2 or (peak == int(bool(bins[1])) and not early))
              and early + bins[2] <= waves, "pending")
        # Callback latencies can overlap the next submit, each other and drain.
        check(sum(times) <= wall and waits <= q*wall and 2*both <= waits
              and both <= wall and ((waits > 0 and sum(times) > 0) if dma else sum(times)+waits == 0), "timing")
    return len(rows)


def review(rows):
    n = validate(rows)
    groups = {}
    for case, r in zip(reduced()["cases"][12:], rows[12:]):
        key = (r["op"], r["size_B"], case["replica"])
        arm = "cpu" if r["mode"] == "cpu" else "qd"+str(r["depth"])
        groups.setdefault(key, {})[arm] = r
    results = []
    for (op, size, replica), variants in sorted(groups.items()):
        r = variants["qd2"]
        wall = {k:v["end_ns"]-v["start_ns"] for k,v in variants.items()}
        writer = {k:v["writer_ns"] for k,v in variants.items()}
        results.append(dict(op=op, size_B=size, replica=replica, wall_ns=wall,
                            writer_ns=writer, waves=r["waves"], reps=r["reps"],
                            pending_twice=r["pending_at_last_return"][2],
                            pending_ns=r["qd2_pending_ns"], early_waves=r["early_waves"],
                            qd2_pending_histogram=r["pending_at_last_return"][:3],
                            stages_ns={arm:{key:row[key] for key in
                                ("map_ns", "prep_ns", "submit_ns", "drain_ns", "unmap_ns")}
                                for arm,row in variants.items() if arm != "cpu"}))
    summary = []
    for op,size in sorted({(x["op"], x["size_B"]) for x in results}):
        matched = [x for x in results if (x["op"], x["size_B"]) == (op, size)]
        summary.append(dict(op=op, size_B=size,
            pending_twice=sum(x["pending_twice"] for x in matched),
            waves=sum(x["waves"] for x in matched),
            pending_replicas=sum(x["pending_twice"]>0 for x in matched),
            qd2_wall_ratio={arm:median(x["wall_ns"]["qd2"]/x["wall_ns"][arm] for x in matched)
                            for arm in ("cpu", "qd1")},
            median_wall_ns={k:median(x["wall_ns"][k] for x in matched) for k in ("cpu", "qd1", "qd2")},
            qd2_before_qd1=sum(x["wall_ns"]["qd2"]<x["wall_ns"]["qd1"] for x in matched),
            qd2_before_cpu=sum(x["wall_ns"]["qd2"]<x["wall_ns"]["cpu"] for x in matched)))
    return dict(records=n, pilot=12, matrix=n-12, comparisons=results, summary=summary,
                application_progress=None, physical_parallelism=None, fit_allowed=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rows", type=Path, help="JSON array, pilot first, no seal row")
    print(json.dumps(review(json.loads(cli.parse_args().rows.read_bytes())), indent=2))
