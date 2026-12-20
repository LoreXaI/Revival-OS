"""Small integer CART classifier and reproducible bootstrap reference."""
from collections import Counter
import math
import random

from pilot import FEATURES, PLAN, STAGES

PREFERENCE = ("c2", "c1", "r4")
ABSTAIN = "tie"


def admissible(row, stage):
    return not row["runs"][stage]["reasons"]


def cpu(row, stage):
    return row["runs"][stage]["cpu_ns"]


def winner(row):
    eligible = [s for s in PREFERENCE if admissible(row, s)]
    return min(eligible, key=lambda s: cpu(row, s), default=None)


def fixed_policy(rows):
    if not rows or any(r["cfg"]["split"] != "train" for r in rows):
        raise ValueError("fixed policy requires training families")
    common = [r for r in rows if all(admissible(r, s) for s in STAGES)]

    def objective(s):
        return (sum(not admissible(r, s) for r in rows),
                sum(cpu(r, s)/cpu(r, "c2") for r in common))
    return min(PREFERENCE, key=objective)


def target(row, fixed):
    best = winner(row)
    if not best or row["features"] is None:
        return None
    if admissible(row, fixed) and 100*cpu(row, best) >= 99*cpu(row, fixed):
        return ABSTAIN
    return best


def majority(votes):
    counts = Counter(votes)
    if not counts:
        raise ValueError("empty vote")
    modes = [name for name, n in counts.items() if n == max(counts.values())]
    return modes[0] if len(modes) == 1 else ABSTAIN


def grow(samples, keys, depth, rng=None):
    """Minimize sum of weighted Gini impurities, stable feature/threshold ties."""
    counts = Counter(y for _, y in samples)
    node = dict(n=len(samples), labels=dict(counts), vote=majority(counts.elements()))
    if not depth or len(counts) == 1:
        return node
    if rng:
        keys_here = sorted(rng.sample(keys, math.isqrt(len(keys))))
    else:
        keys_here = keys

    def purity(c, n):
        return sum(v*v for v in c.values()) / n

    best = purity(counts, len(samples))
    pivot = None
    for key in keys_here:
        rows = sorted((x[key], y) for x, y in samples)
        left, right = Counter(), counts.copy()
        for i, (cut, y) in enumerate(rows[:-1], 1):
            left[y] += 1
            right[y] -= 1
            if cut == rows[i][0]:
                continue
            score = purity(left, i) + purity(right, len(rows)-i)
            if score > best + 1e-10:
                best = score
                pivot = key, cut
    if pivot:
        key, cut = pivot
        node.update(key=key, cut=cut,
                    left=grow([(x,y) for x,y in samples if x[key] <= cut], keys, depth-1, rng),
                    right=grow([(x,y) for x,y in samples if x[key] > cut], keys, depth-1, rng))
    return node


def vote(node, features):
    while "key" in node:
        node = node["left" if features[node["key"]] <= node["cut"] else "right"]
    return node["vote"]


def readable(node, indent=""):
    if "key" not in node:
        yield f"{indent}return {node['vote']}  # n={node['n']}"
        return
    yield f"{indent}if {node['key']} <= {node['cut']}:"
    yield from readable(node["left"], indent+"    ")
    yield indent+"else:"
    yield from readable(node["right"], indent+"    ")


def fit(rows):
    fixed = fixed_policy(rows)
    samples = [(r["features"], y) for r in rows if (y := target(r, fixed)) is not None]
    if not samples:
        raise ValueError("no valid labeled training windows")
    rng = random.Random(PLAN["forest_seed"])
    forest = [grow(rng.choices(samples, k=len(samples)), FEATURES, 5, rng)
              for _ in range(17)]
    return dict(fixed=fixed, labels=dict(Counter(y for _, y in samples)),
                tree=grow(samples, FEATURES, 3), reduced=grow(samples, FEATURES[:5], 3),
                forest=forest)


def choose(model, features):
    """Return policy -> (stage, abstention reason). Never read outcome here."""
    fixed = model["fixed"]
    results = {k:(k, None) for k in STAGES}
    results["static"] = (fixed, None)
    if features is None:
        for k in ("heuristic", "tree", "reduced", "forest"):
            results[k] = (fixed, "prefix")
        return results
    results["heuristic"] = ("c2" if features["rx_permille"] >= 500 else "r4", None)
    preds = {k: vote(model[k], features) for k in ("tree", "reduced")}
    preds["forest"] = majority(vote(t, features) for t in model["forest"])
    for k, stage in preds.items():
        results[k] = (fixed, "tie") if stage == ABSTAIN else (stage, None)
    return results
