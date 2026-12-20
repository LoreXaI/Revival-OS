"""Audit already closed download-ack rows without changing acquisition order."""
from itertools import product

IMAGES = ("R0", "ETH-H", "R1", "ETH-H", "R0")
CONTRASTS = (
    ("guard_forward", 1, 2), ("allocator_forward", 2, 3),
    ("allocator_return", 4, 3), ("guard_return", 5, 4),
    ("eth_h_drift", 2, 4), ("r0_drift", 1, 5),
)


def index(rows, steps):
    """Use step as well as image, since both controls occur twice."""
    if type(steps) is not int or not 2 <= steps <= len(IMAGES):
        raise ValueError("expected 2 to 5 consecutive closed steps")
    expected = set(product(range(1, steps+1), (1, 2, 3)))
    result = {}
    for row in rows:
        key = row["step"], row["replicate"]
        if any(type(n) is not int for n in key) or key not in expected or key in result:
            raise ValueError("unexpected or repeated step/replicate")
        step, rep = key
        if (row["image"] != IMAGES[step-1] or row["phase"] != "F1" or
                row["load"] != "download-ack" or row["run_id"] != f"r{rep}-1"):
            raise ValueError("inconsistent image, phase, load or run")
        result[key] = row
    if result.keys() != expected:
        raise ValueError("incomplete set of replicates")
    return result


def compare(rows, steps, calibration, method):
    """Use B's pinned schedule, limits and contrast. This is not a gate."""
    observed = index(rows, steps)
    planned = index((r for r in method.m.schedule("R1")
                     if r["phase"] == "F1" and r["load"] == "download-ack"
                     and r["step"] <= steps), steps)
    for key, row in observed.items():
        if any(row[k] != planned[key][k] for k in method.x.CONFIG):
            raise ValueError("plan mismatch")
    margins = method.limits(calibration, "download-ack")
    return {name: [method.contrast(observed[a, rep], observed[b, rep], margins)
                   for rep in (1, 2, 3)]
            for name, a, b in CONTRASTS if max(a, b) <= steps}
