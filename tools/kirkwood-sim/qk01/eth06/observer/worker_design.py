"""Offline stock/direct design sensitivity. No live observations or scoring."""
from hashlib import sha256
from itertools import combinations
from functools import lru_cache
import json
from pathlib import Path
from random import Random
from statistics import median
import sys

INPUT = "7989addc1e65055a51ee493511815d4dda4c5c9913c671d50237d3ac81ce05e9"
SEED = 20261222
RUNS = 4096
DIRECT_NS = 6 * 17_181_512 + 1_976_375


@lru_cache(None)
def orders(n):
    if n not in (4, 6, 8):
        raise ValueError(n)
    # +1 when direct comes first. The last-minus-first delta then favors direct.
    return tuple(tuple(1 if i in first else -1 for i in range(n))
                 for first in combinations(range(n), n // 2))


def score(y, assignment):
    return sum(a * b for a, b in zip(y, assignment, strict=True))


def exact(y, assignment):
    """Integer numerator and denominator of the inclusive one-sided p-value."""
    choices = orders(len(y))
    if assignment not in choices:
        raise ValueError("unbalanced assignment")
    observed = score(y, assignment)
    return sum(score(y, other) >= observed for other in choices), len(choices)


@lru_cache(None)
def switches(assignment):
    return tuple(tuple(i for i, z in enumerate(other) if z != assignment[i])
                 for other in orders(len(assignment)) if other != assignment)


def critical(y, assignment):
    """Strict lower endpoint in 1/24 units, for a constant additive shift.

    Under an adjusted null the observed assignment loses to or ties each
    alternative when the proposed shift reaches the mean signed contrast
    on the switched positions. Switch sizes are 2, 4, 6 or 8.
    """
    k = len(orders(len(y))) // 20
    if not k:
        return None
    gains = [v*z for v, z in zip(y, assignment, strict=True)]
    gaps = [sum(gains[i] for i in ix) * (24 // len(ix))
            for ix in switches(assignment)]
    return sorted(gaps)[k - 1]


def replay(d):
    rows = []
    for effect in (0, 10, 20, 40, 50, 60, 70, 80, 100, 110):
        passed = 0
        for z in orders(6):
            y = tuple(v + effect*s for v, s in zip(d, z, strict=True))
            num, den = exact(y, z)
            if (num*20 <= den) != (critical(d, z) + effect*24 > 0):
                raise ValueError("rank mismatch")
            passed += num*20 <= den
        rows.append(dict(effect_ms=effect, significant=passed, assignments=den))
    return rows


def simulated(errors, n, block, run):
    # For exchangeable synthetic errors every balanced assignment is equivalent.
    # This shortcut does not apply to the chronological six-pair replay.
    rng = Random(SEED)
    z = orders(n)[0]
    width = min(block, run)
    if block % width:
        raise ValueError("partial correlation group")
    sampled = []
    for _ in range(RUNS):
        y = tuple(width * sum(rng.choice(errors) for _ in range(block // width))
                  for _ in range(n))
        sampled.append((score(y, z), critical(y, z)))
    points = {}
    lo = DIRECT_NS * block // 10_000_000 * 10
    for gain in sorted({m*block for m in (0, 10, 20, 40, 60, 80, 100, 110)}
                       | {lo, lo+10, 100, 110}):
        limits = [c + 24*gain for _, c in sampled if c is not None]
        points[str(gain)] = dict(
            reject_zero=sum(x > 0 for x in limits),
            estimate_over_2pct=sum((v+n*gain)*10 > 394*n*block for v, _ in sampled),
            lower_over_2pct=sum(x*10 > 394*24*block for x in limits))
    return points


def design(source):
    raw = Path(source).read_bytes()
    if sha256(raw).hexdigest() != INPUT:
        raise ValueError("wrong input")
    ms = [10 * (r["worker_ticks"]["user"] + r["worker_ticks"]["system"])
          for r in json.loads(raw)]
    d = [b-a for a, b in zip(ms[::2], ms[1::2], strict=True)]
    if median(ms) != 1970 or d != [-40, 20, 10, -10, 90, -30]:
        raise ValueError("unexpected worker observations")
    errors = tuple(s*v for v in d for s in (-1, 1))
    return dict(schema="worker-order-sensitivity-1", authorizes_load=False,
                fit_allowed=False, input_sha256=INPUT, baseline_ms=median(ms),
                observed_deltas_ms=d, direct_hypothesis_ns=DIRECT_NS,
                chronological=replay(d), seed=SEED, trials=RUNS,
                unit="effect keys are total saved ms per block, NOT per GET",
                exploratory_utility_ms_per_get=39.4,
                simulations=[dict(pairs=n, gets=block, same_error_for=run, error_scale=scale,
                                  orders=len(orders(n)),
                                  by_gain_ms=simulated([scale*v for v in errors], n, block, run))
                             for n in (4, 6, 8) for block in (1, 5, 10, 20)
                             for run in sorted({1, min(5, block), block})
                             for scale in ((1, 2) if block == 10 else (1,))])


if __name__ == "__main__":
    print(json.dumps(design(sys.argv[1]), indent=2, sort_keys=True))
