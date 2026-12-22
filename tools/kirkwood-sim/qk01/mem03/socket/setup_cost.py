# SPDX-License-Identifier: GPL-3.0-or-later
"""Report stock AF_ALG work by scope. No deduction of timing overhead."""
import argparse
import json
from pathlib import Path
from statistics import median

from .setup_plan import summarize
from .utility import calculate


def compare(rows):
    checked = summarize(rows)
    counts = calculate()
    totals = checked["inclusive_stages"]
    repeats = counts["get"]["saved_pairs"]
    samples = [r["result"]["stages"] for r in rows if r["id"].endswith("-setup")]
    parents = ("socket", "bind", "alg_set_key", "close_parent")
    children = ("accept4_repeat", "close_child_repeat")
    first = ("accept4_first", "close_child_first")
    if len(samples) != 7 or repeats != totals[children[0]]["n"]:
        raise ValueError("unexpected GET geometry")
    costs = {}
    for unit, metric in checked["metrics"].items():
        def cost(groups, source=totals):
            return sum(source[g][unit] for g in groups)

        pairs = [cost(children, s) / s["accept4_repeat"]["n"] for s in samples]
        per_read = [cost(parents, s) for s in samples]
        costs[unit] = dict(
            parent_leaf_total=cost(parents),
            parent_lifecycle_inclusive=cost(("start", "finish")),
            first_pairs_total=cost(first),
            repeated_pairs_total=cost(children),
            repeated_pair_mean=cost(children) / repeats,
            full_pair_median=median(pairs[:-1]), residue_pair_mean=pairs[-1],
            parent_leaves_per_read=per_read,
            serial_parent_leaves_after_first=sum(per_read[1:]),
            empty_inner_mean=totals["empty"][unit] / totals["empty"]["n"],
            empty_loop_per_iteration=metric["empty_loop_total"] / totals["empty"]["n"],
            setup_minus_net_sum=sum(metric["setup_minus_net"]),
            full_setup_minus_net_median=metric["full_median"],
            residue_setup_minus_net=metric["residue"])
    return dict(schema="mem02-s1-socket-cost-v1", paired_reads=len(samples),
                saved_pairs_in_message_replay=repeats, observed_stock=costs,
                comparisons_same_mod64=checked["same_workspace_mod64"],
                sensitivity=rejection_curve(),
                utility_scenarios=counts["conditional_net_us_per_saved_pair"],
                worker_saving_ns=None, fit_allowed=False, promotion=None)


def rejection_curve():
    """Exact rejection frequency for six balanced pairs, assuming synthetic noise.

    At 5%, of 20 balanced orders only a strict maximum can reject.
    All exchanges have positive cost iff the minimum in each order group
    sums to a positive number. Model the two groups independently.
    """
    from collections import Counter
    from .utility import read

    data = read("eth06/worker-aa-v1/reduced.json",
                "108880a593ac9cf8804f8c479b36f8e193d4bfc8c6a27f6a61aaabbba68b48ca")
    ticks = [s["worker_busy_ns"] for s in data["samples"]]
    if len(ticks) != 12:
        raise ValueError("incomplete stock contrasts")
    diffs = [abs(b-a) for a, b in zip(ticks[::2], ticks[1::2])]
    effects_ms = (0, 2, 4, 6, 8, 10, 12, 16, 20, 30, 40)
    scenarios = {}
    for repeats in (1, 5):
        counts = {0: 1}
        for _ in range(repeats):
            totals = Counter()
            for v, count in counts.items():
                for x in diffs:
                    totals[v+x] += count
                    totals[v-x] += count
            counts = totals
        minimum = {}
        tail = 0
        for v in sorted(counts, reverse=True):
            minimum[v] = (tail+counts[v])**3 - tail**3
            tail += counts[v]
        scenarios["common" if repeats == 1 else "independent"] = [
            sum(c*d for x, c in minimum.items() for y, d in minimum.items()
                if x+y+2*effect*1000000*repeats > 0) / tail**6
            for effect in effects_ms]
    return dict(pairs=6, gets_per_arm=5, alpha=0.05, effects_ms_per_get=list(effects_ms),
                sign_balanced_stock_delta_ns=diffs, rejection_fraction=scenarios,
                scope="synthetic additive shifts before any further tick rounding")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(compare(json.loads(parser.parse_args().rows.read_bytes())),
                     indent=2, sort_keys=True))
