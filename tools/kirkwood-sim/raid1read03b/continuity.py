# SPDX-License-Identifier: GPL-3.0-or-later
"""Grouped development checks for continuity, unrelated to SMART or NAS fitting."""
from dataclasses import dataclass
from hashlib import sha256
import json

from raid1read03.cache import DEST

PIN = "46fafdf2e7a6b6fa3e57e0589e4a84bc9541327419e2a6381a44d92c67d8526b"
# Fixed, coarse candidate cuts. All comparisons use '<'.
CUTS = {"free": [512, 1024, 2048, 4096, 8192, 16384, 32768],
        "inactive": [2048, 4096, 8192, 16384, 32768, 49152],
        "previous": [1, 8, 16, 24, 32]}


@dataclass(frozen=True)
class Sample:
    boot: str
    run: str
    mib: int
    free: int
    inactive: int
    previous: int
    deficit: bool


def samples():
    raw = (DEST/"arms.json").read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("unplanned source")
    for key, arm in json.loads(raw)["arms"].items():
        grants = dict(arm["grants"])
        vm = {kib: (free, inactive) for kib, _, _, free, inactive in arm["cache"]}
        step = 16*1024
        for pos in range(2*step, 16*step, step):
            yield Sample(arm["seal"], key, pos//1024, *vm[pos],
                         grants[pos]-grants[pos-step], grants[pos+step]-grants[pos] < 32)


def fit(rows, depth=2):
    """Exhaustive integer splits. Score = errors, splits. Stable tie order."""
    positive = sum(row.deficit for row in rows)
    best = (min(positive, len(rows)-positive), 0, int(positive*2 > len(rows)))
    if depth and best[0]:
        for feature, points in CUTS.items():
            for value in points:
                low = [r for r in rows if getattr(r, feature) < value]
                if min(len(low), len(rows)-len(low)) < 4:
                    continue
                high = [r for r in rows if getattr(r, feature) >= value]
                a, b = fit(low, depth-1), fit(high, depth-1)
                score = a[0]+b[0], a[1]+b[1]+1
                if score < best[:2]:
                    best = (*score, (feature, value, a[2], b[2]))
    return best


def predict(tree, row):
    while isinstance(tree, tuple):
        feature, point, low, high = tree
        tree = low if getattr(row, feature) < point else high
    return tree


def expression(tree):
    if isinstance(tree, int):
        return str(tree)
    feature, point, low, high = tree
    return f"({feature} < {point} ? {expression(low)} : {expression(high)})"


def score(test, rule):
    errors = [r for r in test if rule(r) != r.deficit]
    return dict(rows=len(test), deficits=sum(r.deficit for r in test),
                errors=len(errors), missed=sum(r.deficit for r in errors),
                false_alarm=sum(not r.deficit for r in errors),
                error_at_mib=[[r.run, r.mib] for r in errors])


def compare(train, test):
    if not train or not test or {x.boot for x in train} & {x.boot for x in test}:
        raise ValueError("missing or shared boot")
    errors, splits, rule = fit(train)
    majority = fit(train, depth=0)[2]
    models = dict(constant=score(test, lambda r: majority),
                  persistence=score(test, lambda r: r.previous < 32),
                  cushion=score(test, lambda r: r.previous < 32 or r.free < 4096),
                  tree=score(test, lambda r: predict(rule, r)))
    keep = all(models["tree"]["errors"] < models[m]["errors"] and
               models["tree"]["missed"] <= models[m]["missed"]
               for m in ("persistence", "cushion"))
    return dict(train=sorted({x.run for x in train}), test=sorted({x.run for x in test}),
                train_errors=errors, splits=splits, rule_c=expression(rule),
                test_scores=models, improves_both=keep)


def evaluate():
    data = list(samples())
    groups = sorted({r.boot for r in data})
    if len(groups) != 2:
        raise ValueError("expected two boot groups")
    folds = [compare([r for r in data if r.boot != key], [r for r in data if r.boot == key])
             for key in groups]
    return dict(cache_source=PIN, folds=folds, prospective=False, causal=False,
                keep_hypothesis=all(f["improves_both"] for f in folds))
