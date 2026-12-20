"""Descriptive pre-fit bounds. The caller supplies already qualified paired replays."""
from collections import Counter
from math import fsum
from statistics import mean

BASE = "c2"
SPLITS = ("train", "validation", "test")
TIMES = ("max_poll_ns",) + tuple(
    f"{service}_p{p}_ns" for service in ("tx", "rx", "refill", "sata", "app")
    for p in (95, 99))
OBJECTIVES = ("cpu_ns", "irq", "polls", "alloc_errors") + TIMES


def _tie(name):
    return name != BASE, name


def _vector(arm):
    # All axes minimized. Absence of a service is shared across the paired arms.
    return tuple(arm[k] for k in OBJECTIVES if arm[k] is not None) + (-arm["available_ns"],)


def _dominates(left, right):
    return left != right and all(a <= b for a, b in zip(left, right, strict=True))


def _paired(row, names):
    arms = row["arms"]
    if arms.keys() != names:
        raise ValueError("unpaired policies")
    if arms[BASE]["reasons"]:
        return {}
    ref = arms[BASE]
    valid = {}
    for name in sorted(arms):
        arm = arms[name]
        if arm["reasons"]:
            continue
        if (arm["status"] != "success" or arm["drops"] or any(arm["unmet"].values())
                or arm["cpu_ns"] <= 0 or arm["offered_bytes"] <= 0
                or arm["offered_bytes"] != ref["offered_bytes"]
                or arm["throughput_MiB_s"] != ref["throughput_MiB_s"]
                or any((arm[k] is None) != (ref[k] is None) for k in TIMES)):
            raise ValueError(f"inconsistent qualification: {row['name']} {name}")
        valid[name] = arm
    return valid


def _stats(values):
    values = list(values)
    observed = [v for v in values if v is not None]
    return dict(n=len(observed), missing=len(values)-len(observed),
                mean_pct=mean(observed) if observed else None,
                max_pct=max(observed, default=None), min_pct=min(observed, default=None),
                wins=sum(v > 0 for v in observed), losses=sum(v < 0 for v in observed))


def _saving(arms, base, candidate):
    if base not in arms or candidate not in arms:
        return None
    a, b = arms[base]["cpu_ns"], arms[candidate]["cpu_ns"]
    return 100 * (a-b) / a


def _latency(pairs, level):
    # Different winners per axis are separate ceilings, never one joint solution.
    result = {}
    for metric in TIMES:
        values, gains, winners = [], [], Counter()
        for arms, info in pairs:
            ref = arms[BASE][metric]
            if ref is None:
                continue
            name = min(info[level], key=lambda k: (arms[k][metric], _tie(k)))
            delta = ref - arms[name][metric]
            values.append(delta)
            if ref:
                gains.append(100 * delta / ref)
            if delta:
                winners[name] += 1
        result[metric] = dict(active=len(values), zero_base=len(values)-len(gains),
                              max_saved_ns=max(values, default=None),
                              winners=dict(winners), **_stats(gains))
    return result


def _case(row, arms, fixed):
    ref = arms[BASE]
    vectors = {k: _vector(v) for k, v in arms.items()}
    efficient = [k for k, v in vectors.items()
                 if not any(_dominates(other, v) for other in vectors.values())]
    cpu = min(arms, key=lambda k: (arms[k]["cpu_ns"], _tie(k)))
    neutral = [k for k, a in arms.items() if a["cpu_ns"] <= ref["cpu_ns"]]
    equal = [k for k in neutral if arms[k]["cpu_ns"] == ref["cpu_ns"]]
    safe = [k for k, v in vectors.items() if _dominates(v, vectors[BASE])]
    unique = len(set(vectors.values()))
    return dict(name=row["name"], split=row["split"], valid=len(arms),
                distinct=unique, equivalent=len(arms)-unique,
                equals_c2=[k for k, v in vectors.items() if v == vectors[BASE]],
                pareto=efficient, dominates_c2=safe, cpu_oracle=cpu,
                neutral=neutral, equal=equal, no_tradeoff=[BASE]+safe,
                fixed_vs_c2=_saving(arms, BASE, fixed),
                oracle_vs_c2=_saving(arms, BASE, cpu),
                oracle_vs_fixed=_saving(arms, fixed, cpu))


def _report(pairs, names):
    cases = [info for _, info in pairs]
    cpu = {field: _stats(c[field] for c in cases)
           for field in ("fixed_vs_c2", "oracle_vs_c2", "oracle_vs_fixed")}
    arms = {}
    for name in sorted(names):
        arms[name] = dict(**_stats(_saving(a, BASE, name) for a, _ in pairs),
                          pareto=sum(name in c["pareto"] for c in cases),
                          dominates_c2=sum(name in c["dominates_c2"] for c in cases),
                          equals_c2=sum(name in c["equals_c2"] for c in cases))
    return dict(n=len(cases), arms=arms, **cpu,
                **{level: _latency(pairs, level) for level in ("neutral", "equal", "no_tradeoff")},
                equivalent=sum(c["equivalent"] for c in cases),
                valid=sum(c["valid"] for c in cases),
                all_equivalent=sum(c["valid"] == len(names) and c["distinct"] == 1 for c in cases),
                c2_dominated=sum(bool(c["dominates_c2"]) for c in cases))


def analyse(rows):
    """Choose one strategy on train, score each split without changing policies."""
    if not rows or BASE not in rows[0]["arms"]:
        raise ValueError("missing C2 control")
    names = set(rows[0]["arms"])
    groups = {k: [] for k in SPLITS}
    excluded, seen = [], set()
    for row in rows:
        key = row["split"], row["name"]
        if key in seen or key[0] not in groups:
            raise ValueError(f"duplicate case or unknown split: {key}")
        seen.add(key)
        arms = _paired(row, names)
        if arms:
            groups[key[0]].append((row, arms))
        else:
            excluded.append(dict(split=key[0], name=key[1], reasons=row["arms"][BASE]["reasons"]))
    train = groups["train"]
    if not train:
        raise ValueError("no qualified training control")
    eligible = sorted(k for k in names if all(k in a for _, a in train))
    fixed = min(eligible, key=lambda k: (-fsum(_saving(a, BASE, k) for _, a in train), _tie(k)))
    splits, cases = {}, []
    for split, group in groups.items():
        if group:
            pairs = [(a, _case(r, a, fixed)) for r, a in group]
            splits[split] = _report(pairs, names)
            cases.extend(info for _, info in pairs)
    return dict(fixed=fixed, train_eligible=eligible, splits=splits, cases=cases, excluded=excluded)
