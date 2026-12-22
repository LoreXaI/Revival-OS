# SPDX-License-Identifier: GPL-2.0-or-later
"""Recompute the paired worker result from relative counters after admission.

This is an offline arithmetic replay. A receipt refers to an external observation.
It cannot attest how a transfer ran, recheck file bytes or authorize a session.
"""
import json
from pathlib import Path
import re
import sys
from statistics import median

from . import decision, deferred, session

ORDER = ["AB", "AB", "BA", "BA", "AB", "BA"]
SCENARIOS_US = [19700, 39400, 59100, 98500]


def replay(rows):
    if type(rows) is not list or len(rows) != 12:
        raise ValueError("need exactly six complete pairs")
    seen = set()
    by_arm = {"A": [], "B": []}
    for i, row in enumerate(rows):
        letter = ORDER[i // 2][i % 2]
        pin = row["manifest_sha256"]
        if (type(pin) is not str or not re.fullmatch("[0-9a-f]{64}", pin)
                or pin in seen or row["arm"] != letter
                or type(row["pair"]) is not int or row["pair"] != i // 2 + 1):
            raise ValueError("unmatched assignment or repeated receipt")
        seen.add(pin)
        measured = session.measure(5, row["boundaries"], row["spans"])
        if (measured["missing_boundaries"] or row["custody"] is not True
                or row["service"] is not True or row["worker_hz"] != 100
                or row["digests"] != [deferred.ZERO] * 5):
            raise ValueError("incomplete observations")
        by_arm[letter].append(measured)

    def totals(letter):
        return [r["cumulative"]["worker_ticks"] for r in by_arm[letter]]

    trials = [decision.decide(ORDER, totals("A"), totals("B"), 5, threshold)
              for threshold in SCENARIOS_US]
    split = {}
    for part in ("first", "steady", "cumulative"):
        delta = [10 * (a[part]["worker_ticks"] - b[part]["worker_ticks"]) / a[part]["count"]
                 for a, b in zip(by_arm["A"], by_arm["B"])]
        mid = median(delta)
        split[part] = dict(ms_per_get=delta, median=mid,
                           mad=median(abs(x - mid) for x in delta))
    return dict(local_only={k: v for k, v in trials[0].items() if k != "utility"},
                sensitivity=[trial["utility"] for trial in trials],
                stock_minus_direct=split)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("expected path to observations.json")
    print(json.dumps(replay(json.loads(Path(sys.argv[1]).read_bytes())),
                     sort_keys=True, indent=2, allow_nan=False))
