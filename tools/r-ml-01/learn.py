"""Finite policy search on complete ARM926 sessions, without event labels."""
import csv
import json
import math
import sys
from statistics import median, mean

METRICS = ("app_ms", "total_ms", "ticks", "p95", "max")
WEIGHTS = (.30, .25, .15, .20, .10)
R = 0xfdfdfdfd
EMPTY = 0x01010101
READ = 0xfd00fd00
MANUAL = (0, R, EMPTY, READ)


def rules():
    """Enumerate a small grammar. x = progress + 2*io + 4*other + 8*read + 16*write."""
    bases = (
        ("0u", lambda x: False),
        ("(x & 7u) != 1u", lambda x: x & 7 != 1),
        ("(x & 7u) == 0u", lambda x: x & 7 == 0),
        ("(x & 1u) == 0u", lambda x: x & 1 == 0),
    )
    gates = (
        ("", lambda x: True),
        ("(x & 8u) != 0u", lambda x: bool(x & 8)),
        ("(x & 16u) == 0u", lambda x: not x & 16),
    )
    catalog = {}
    for i, (head, test) in enumerate(bases):
        for j, (tail, gate) in enumerate(gates):
            if (i, j) in {(0, 1), (0, 2), (2, 2), (3, 1)}:
                continue
            mask = sum(1 << x for x in range(32) if test(x) and gate(x))
            expression = head + (" && " + tail if j else "")
            if (i, j) == (3, 2):
                expression = "(x & 17u) == 0u"
            if (i, j) == (2, 1):
                expression = "(x & 15u) == 8u"
            catalog[mask] = {"c": expression, "features": (0, 3, 3, 1)[i] + bool(j)}
    return catalog


def parse(rows):
    groups = {"train": {}, "select": {}}
    known = rules()
    universe = None
    for row in rows:
        fold = row["fold"]
        if fold == "test":
            continue
        if fold not in groups:
            raise ValueError(f"unknown fold {fold}")
        case, order = row["case"].strip(), row["order"].strip()
        mask = int(row["mask"])
        data = tuple(float(row[k]) for k in METRICS)
        if not case or not order or mask not in known:
            raise ValueError("case, order or mask")
        if not all(math.isfinite(x) and x > 0 for x in data) or data[-1] < data[-2]:
            raise ValueError("invalid dose or latencies")
        block = groups[fold].setdefault(case, {}).setdefault(order, {})
        if mask in block:
            raise ValueError(f"duplicate {fold}/{case}/{order}/{mask}")
        block[mask] = data
    if groups["train"].keys() & groups["select"].keys():
        raise ValueError("shared scenario")
    for cases in groups.values():
        if not cases:
            raise ValueError("missing fold")
        for orders in cases.values():
            for block in orders.values():
                if universe is None:
                    universe = sorted(block)
                if sorted(block) != universe or not {0, R}.issubset(block):
                    raise ValueError("unpaired policies")
    if not set(universe).difference(MANUAL):
        raise ValueError("no synthetic policy")
    return groups, universe


def dominates(x, y):
    return all(a <= b for a, b in zip(x, y)) and x != y


def fold_stats(cases, masks):
    out = {}
    for m in masks:
        effects = {}
        for case, orders in sorted(cases.items()):
            # Every case has equal weight regardless of the number of drains.
            delta = [tuple(100 * (x / y - 1) for x, y in zip(pair[m], pair[R]))
                     for _, pair in sorted(orders.items())]
            center = tuple(map(median, zip(*delta)))
            loss = sum(a*b for a, b in zip(center, WEIGHTS))
            effects[case] = dict(n=len(delta), pct=center, loss=loss,
                                 worst_order_pct=list(map(max, zip(*delta))))
        means = tuple(map(mean, zip(*(e["pct"] for e in effects.values()))))
        worst = max(e["loss"] for e in effects.values())
        avg = mean(e["loss"] for e in effects.values())
        out[m] = dict(cases=effects, mean_pct=means, worst_case_loss=worst,
                      risk=.75*avg + .25*worst)
    for m in masks:
        out[m]["pareto"] = not any(dominates(out[p]["mean_pct"], out[m]["mean_pct"])
                                   for p in masks)
    return out


def choose(groups, masks, category):
    catalog = rules()
    pool = [m for m in masks if (m in MANUAL) == (category == "manual")]
    train = fold_stats(groups["train"], pool)
    shortlist = [m for m in pool if train[m]["pareto"]]
    select = fold_stats(groups["select"], shortlist)
    losses = {m: max(train[m]["risk"], select[m]["risk"]) for m in shortlist}
    penalties = {m: losses[m] + .25*catalog[m]["features"] for m in shortlist}
    best = min(shortlist, key=lambda m: (penalties[m], catalog[m]["features"], m))
    return dict(mask=best, train_front=shortlist, risk=losses,
                score=penalties, within_2pp=[m for m in shortlist if penalties[m] <= penalties[best]+2])


def solve(rows):
    groups, masks = parse(rows)
    auto = choose(groups, masks, "auto")
    manual = choose(groups, masks, "manual")
    stability = {}
    for fold, cases in groups.items():
        if len(cases) < 2:
            continue
        stability[fold] = {}
        for case in cases:
            subset = dict(groups)
            subset[fold] = {k:v for k,v in cases.items() if k != case}
            stability[fold][case] = choose(subset, masks, "auto")["mask"]
    return dict(winner_mask=auto["mask"], manual_mask=manual["mask"],
                winner_c=rules()[auto["mask"]]["c"], metrics=METRICS, weights=WEIGHTS,
                candidates={m:rules()[m] for m in masks}, auto=auto, manual=manual,
                leave_one_case_out=stability,
                folds={k:fold_stats(cases, masks) for k,cases in groups.items()})


if __name__ == "__main__":
    with open(sys.argv[1], newline="", encoding="utf-8") as stream:
        print(json.dumps(solve(csv.DictReader(stream)), allow_nan=False, sort_keys=True, indent=2))
