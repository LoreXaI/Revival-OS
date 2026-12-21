"""Conditional sensitivity for cumulative SMB blocks from the stock AA extract."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys

LENGTHS = (1, 5, 10, 20)
TICK_MS = 10
EFFECT_MS = 105
FLOOR_MS = 100
GAP_MS = EFFECT_MS - FLOOR_MS


def distribution(deltas, length, block):
    draws = Counter(sign * delta for delta in deltas for sign in (-1, 1))
    result = Counter({0: 1})
    for pos in range(0, length, block):
        copies = min(block, length - pos)
        combined = Counter()
        for value, count in result.items():
            for draw, frequency in draws.items():
                combined[value + copies * draw] += count * frequency
        result = combined
    return result


def summarize_noise(weights, length, drift_ms):
    total = sum(weights.values())
    absolute = Counter()
    for value, count in weights.items():
        absolute[abs(value)] += count
    mass = 0
    for value, count in sorted(absolute.items()):
        mass += count
        if mass * 10 >= 9 * total:
            p90 = value / length
            break
    return {
        "p90_absolute_error_ms_per_get": p90,
        "fraction_abs_error_under_5ms": sum(
            n for x, n in weights.items() if abs(x) < GAP_MS * length
        ) / total,
        "fraction_apparent_saving_over_100ms_if_true_105ms": sum(
            n for x, n in weights.items() if EFFECT_MS * length + x > FLOOR_MS * length
        ) / total,
        "fraction_apparent_saving_over_100ms_if_true_105ms_and_bias_minus_20ms": sum(
            n for x, n in weights.items() if (EFFECT_MS - drift_ms) * length + x > FLOOR_MS * length
        ) / total,
    }


def range_summary(values):
    return dict(min=min(values), median=median(values), max=max(values))


def evaluate(evidence, worker):
    costs = worker["costs"]["worker"]
    deltas, drift = costs["delta_ms"], costs["drift_ms"]
    windows = evidence["windows"]
    if (worker["original_decision"] != "suspended"
            or len(deltas) != 6 or len(windows) != 12
            or any(type(x) is not int or x % TICK_MS for x in deltas)
            or drift != 20
            or any(not 0 < w["get_ns"] < w["custody_ns"] < 25 * 10**9 for w in windows)):
        raise ValueError("unexpected stock AA extract")
    points = []
    for length in LENGTHS:
        scenarios = {"independent": 1, "blocks_of_five": 5, "shared_by_entire_sequence": length}
        points.append(dict(
            gets=length,
            useful_MiB=49 * length,
            custody_seconds_linear_sensitivity=range_summary([
                (w["custody_ns"] + (length - 1) * w["get_ns"]) / 10**9 for w in windows
            ]),
            get_seconds_linear_sensitivity=range_summary([
                length * w["get_ns"] / 10**9 for w in windows
            ]),
            only_boundary_counter_quantization_contrast_bound_ms_per_get=4 * TICK_MS / length,
            modeled_local_cpu_signal_ms_per_get=dict(each=EFFECT_MS, first_only=EFFECT_MS / length,
                                                     regime_only=EFFECT_MS * (length - 1) / length),
            scenarios={key: summarize_noise(distribution(deltas, length, block), length, drift)
                       for key, block in scenarios.items()},
        ))
    return dict(
        schema="sys01-cumulative-worker-sensitivity-v1", original_decision=worker["original_decision"],
        signed_pair_deltas_ms=deltas, first_last_worker_drift_ms=drift, results=points,
        modeling=dict(origin="fresh-session AA contrasts only", same_session_data=False,
                      simulation="exact discrete resampling; balanced random sign per independent block",
                      tick_note="counter quantization already present in noise; not added again",
                      hypothetical_signal_ms=EFFECT_MS, comparison_reference_floor_ms=FLOOR_MS),
        no_fit=True, authorizes_load=False,
    )


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    evidence = json.loads((folder / "input.json").read_bytes())
    worker = json.loads((folder.parent / "worker-aa-v1/worker.json").read_bytes())
    print(json.dumps(evaluate(evidence, worker), sort_keys=True, indent=2, allow_nan=False))
