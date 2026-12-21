"""Exact balanced-pair inference for a single predeclared Samba worker block.

A = stock, B = direct. Each arm transfers the same number of 49 MiB GETs.
Inputs are complete chronological pairs of *arm totals*, not GET samples.
Assignment must be uniform over all balanced orders. The caller verifies
identity, coverage, integrity, reset between arms and absence of carryover.
The sharp null is no effect in any period. The lower bound additionally
assumes a common additive saving. No runtime or rollout decision is made.
"""
from fractions import Fraction
from itertools import combinations
from math import comb
from statistics import median


def _positive(value):
    # Reject bool, coerced numbers and integers unsafe in common JSON readers.
    return type(value) is int and 0 < value < 2**53


def _units(us):
    return {"ms_per_get": float(us / 1000), "ms_per_mib": float(us / 49000)}


def _summary(values):
    return {"pairs": len(values),
            "mean": _units(sum(values) / len(values)),
            "median": _units(median(values)),
            "positive": sum(v > 0 for v in values),
            "zero": values.count(0),
            "negative": sum(v < 0 for v in values)}


def decide(orders, stock_ticks, direct_ticks, dose, utility_us):
    """Report CPU savings, positive for lower direct CPU. Threshold is µs/GET.

    Lists must contain exactly six or eight pairs. Each positive integer
    tick count is delta(utime + stime) for one worker across an entire arm
    at 100 Hz. The positive integer utility threshold is supplied explicitly.
    Exact rational comparisons precede the floating-point display conversion.
    """
    if any(type(x) is not list for x in (orders, stock_ticks, direct_ticks)):
        raise ValueError("expected three lists")
    n = len(orders)
    if n not in (6, 8) or len(stock_ticks) != n or len(direct_ticks) != n:
        raise ValueError("incomplete or unsupported number of pairs")
    if (any(type(z) is not str or z not in ("AB", "BA") for z in orders)
            or orders.count("AB") != n // 2):
        raise ValueError("expected balanced AB and BA")
    if type(dose) is not int or dose not in (1, 5, 10, 20):
        raise ValueError("unsupported GET count per arm")
    if not _positive(utility_us) or not all(map(_positive, stock_ticks + direct_ticks)):
        raise ValueError("expected positive, exact integer ticks and utility")

    savings = [Fraction((a-b) * 10000, dose)
               for a, b in zip(stock_ticks, direct_ticks)]
    groups = {z: [v for v, label in zip(savings, orders) if z == label]
              for z in ("AB", "BA")}
    # An alternative balanced allocation exchanges r AB and r BA pairs.
    # After removing a proposed constant saving h, the observed score
    # minus the alternative score is 2 * sum(v-h) on those 2r positions.
    # Keep duplicate crossing values: distinct allocations count even at ties.
    crossings = sorted(
        (sum(left) + sum(right)) / (2*r)
        for r in range(1, n//2 + 1)
        for left in combinations(groups["AB"], r)
        for right in combinations(groups["BA"], r))
    denominator = comb(n, n//2)
    if len(crossings) + 1 != denominator:
        raise ArithmeticError("incomplete randomization set")
    # Include the observed allocation. A tie is never broken at random.
    numerator = 1 + sum(v <= 0 for v in crossings)
    # First h with p(h) > 0.05. Equality at the endpoint is not rejected.
    lower = crossings[denominator // 20 - 1]
    return {
        "schema": "worker-paired-1",
        "ticks_per_second": 100, "gets_per_arm": dose, "mib_per_get": 49,
        "effect": _summary(savings),
        "by_order": {z: _summary(v) for z, v in groups.items()},
        "both_orders": {
            "mean_positive": all(sum(v) > 0 for v in groups.values()),
            "median_positive": all(median(v) > 0 for v in groups.values())},
        "exact": {"numerator": numerator, "denominator": denominator,
                  "ties_including_observed": 1 + crossings.count(0),
                  "reject_zero_5pct": 20 * numerator <= denominator},
        "lower95": {"model": "constant-additive-saving",
                    "inclusive": True, **_units(lower)},
        "utility": {"threshold_us_per_get": utility_us,
                    "mean_above": sum(savings) > n * utility_us,
                    "lower95_above": lower > utility_us},
    }
