# SPDX-License-Identifier: GPL-3.0-or-later
"""Passive, matched-time service accounting on the two frozen X0D series."""
import gzip
from bisect import bisect_right
from hashlib import sha256
from itertools import accumulate
import json
from statistics import median

from . import native_reader, replay
from .parity import M, UNIT, require

PINS = {
    "v1": "8d17b9461ad48dcee0dfb4db00e32e421b8acb2d6c4e2fab63fafe953099a924",
    "native-v1": "baf62cb0dd6bc0c51c2fb1bf3a997ced8aa1d3b81c3d4c137527fa3b9dc55496",
}


def verify(directory, digest):
    index = (directory / "SHA256SUMS.txt").read_bytes()
    require(sha256(index).hexdigest() == digest, "changed inventory")
    for line in index.decode().splitlines():
        expected, name = line.split("  ")
        require(sha256((directory / name).read_bytes()).hexdigest() == expected, name)


def timeline(record):
    r, x = record["reader"], record["xor"]
    start = x["start_ns"]
    times = (r["completed_ns"] if "completed_ns" in r
             else list(accumulate(r["gaps_ns"])))
    require(r["begin_ns"] == 0 and times[-1] >= start + 1000*M
            and 0 < x["end_ns"]-start <= r["stopped_ns"]-start < 1000*M, "coverage")
    return start, times, x["end_ns"]-start, r["stopped_ns"]-start


def partition(t, cuts):
    """Completed units in (left,right]. A unit crossing a cut is charged once."""
    start, times, _, _ = t
    require(all(a <= b for a, b in zip(cuts, cuts[1:])), "cuts")
    indices = [bisect_right(times, start+c) for c in cuts]
    return [b-a for a, b in zip(indices, indices[1:])]


def contrast(control, test):
    # Identical cuts relative to each arm's internal start. Finishing the loop
    # does not mean returning from the syscall: guards may still be running.
    a, b = timeline(control), timeline(test)
    cuts = [0, min(500*M, a[2], b[2]), min(500*M, max(a[3], b[3])), 500*M, 1000*M]
    left, right = partition(a, cuts), partition(b, cuts)
    delta = [y-x for x, y in zip(left, right, strict=True)]
    return dict(control=control["id"], test=test["id"], cuts_ns=cuts,
                both_returned_ns=max(a[3], b[3]),
                control_units=left, test_units=right, delta_units=delta,
                delta_500=sum(delta[:3]), delta_1000=sum(delta))


def native_cost(record, row):
    x = record["xor"]
    dma = x["mode"] == "dma0"
    n = 2048 if dma else 0
    require(x["cb_after_return"] == x["nvcsw"] == n and record["irq"] == [n, 0],
            "unexpected completion profile")
    # a,b: submit, c,e: drain, d: callback timestamp, before complete().
    # (b-a)+(e-c)-(d-a)=(e-d)-(c-b). c>=b. No scheduler attribution.
    lower = x["submit_ns"] + x["drain_ns"] - x["submit_to_cb_ns"]
    t = timeline(record)
    return dict(id=row["id"], arm=row["arm"], map_release_ns=x["map_ns"]+x["unmap_ns"],
                native_call_ns=x["cpu_xor_ns"], body_ns=row["wall_ns"], writer_ns=x["writer_ns"],
                wall_minus_writer_ns=row["wall_ns"]-x["writer_ns"],
                phases_unassigned_ns=row["wall_ns"]-sum(row["phases_ns"].values()),
                callback_to_drain_end_min_ns=max(0, lower) if dma else None,
                scheduler_ns=None, sleep_ns=None, wakeups=None, irq25=n,
                callbacks=x["callbacks"], voluntary=x["nvcsw"], maps=x["maps"], unmaps=x["unmaps"],
                after_return_ns=max(0, 500*M-t[3]),
                after_return_units=partition(t, [min(t[3], 500*M), 500*M])[0])


def report():
    base = replay.DATA.parent
    for name, digest in PINS.items():
        verify(base / name, digest)
    _, scalar, errors = replay.check()
    folder = base / "native-v1"
    controls = json.loads((folder / "controls.json").read_bytes())
    for i, record in enumerate(controls, 1):
        x = record["xor"]
        require(x["seq"] == i and x["verified"] and not x["held"] and not x["error"]
                and x["bad_reqs"] == x["bad_bytes"] == (768 if i % 2 == 0 else 0),
                "diagnostic mismatch")
    series = json.loads(gzip.decompress((folder / "reader.json.gz").read_bytes()))
    result = native_reader.reduce_series(**series)
    require(series["first_seq"] == len(controls)+1 == 5 and
            json.loads(json.dumps(result, allow_nan=False)) ==
            json.loads((folder / "result.json").read_bytes()), "native replay")
    records = series["records"]
    costs = [native_cost(rec, row) for rec, row in zip(records, result["rows"], strict=True)]
    pairs = []
    for i in range(0, len(records), 2):
        arms = {r["xor"]["mode"]: r for r in records[i:i+2]}
        pairs.append(contrast(arms["cpu"], arms["dma0"]))
    raw = json.loads(gzip.decompress((base / "v1/reader.json.gz").read_bytes()))
    index = {x["id"]: x for x in raw}
    old = []
    for i in range(0, len(raw), 3):
        triple = scalar["rows"][i:i+3]
        by_arm = {x["arm"]: index[x["id"]] for x in triple}
        for ref, test in (("cpu", "qd1"), ("qd1", "qd2")):
            old.append(dict(size_B=triple[0]["size_B"], reference=ref, variant=test,
                            **contrast(by_arm[ref], by_arm[test])))
    sweep = json.loads((base / "v1/native.json").read_bytes())["sensitivity"]
    limits = [min(x["min_pct"] for x in sweep), max(x["max_pct"] for x in sweep)]
    def mid(arm, field):
        return median(r[field] for r in costs if r["arm"] == arm)
    return dict(schema="mem03-service-v1", source_kind="physical_replay", fit_allowed=False,
                promotion=False, inventories=PINS, scalar_series_windows=len(raw), unit_B=UNIT, diagnostics=len(controls),
                template="arm4regs/do_3", native_rows=costs, native_pairs=pairs, scalar_pairs=old,
                median_map_release_ns=mid("dma0_qd1", "map_release_ns"),
                median_native_call_ns=mid("xor_blocks", "native_call_ns"),
                prior_grid_range_pct=limits, measured_paired_pct=result["median_pct"],
                measured_minus_lower_pp=result["median_pct"]-limits[0],
                prior_residual_sign=errors["sign"],
                prior_median_errors=[{k:g[k] for k in ("size_B", "arm", "median_error")}
                                     for g in errors["groups"]])
