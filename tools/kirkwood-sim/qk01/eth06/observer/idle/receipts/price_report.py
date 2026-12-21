#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the CPU, wall, guest syscall and contention contracts."""
import json
from pathlib import Path
from statistics import median
import sys

if not __debug__:
    raise RuntimeError("Run with assertions enabled")
a, b = [json.loads(Path(s).read_bytes()) for s in sys.argv[1:]]
assert a["inputs"] == b["inputs"] and a["fit_allowed"] is b["fit_allowed"] is False
out = {"fit_allowed": False, "clock": "host qemu-user"}
orders = ("ABC", "BCA", "CAB", "CBA", "ACB", "BAC") * 2


def stats(series):
    assert len(series) == 12
    return dict(n=len(series), minimum=min(series), median=median(series),
                maximum=max(series), positive=sum(v > 0 for v in series))


def aggregate(rows, names, name):
    out[name] = {}
    for unit in ["wall_ns", "child_cpu_us"]:
        result = {}
        for op in names:
            vals = []
            for row in rows:
                assert all(isinstance(e[unit], int) and e[unit] > 0 for e in row.values())
                value = row[op[0]][unit]
                if len(op) > 1:
                    value += row[op[-1]][unit] * (1 if op[1] == "+" else -1)
                vals.append(value)
            result[op] = stats(vals)
        out[name][unit] = result


for name in ("empty", "rolling", "retention"):
    d = b if name == "retention" else a
    plan = ("SL", "LS") * 6 if d is b else orders
    assert tuple("".join(e["arm"] for e in row) for row in d[name]) == plan
    for row in d[name] + [d[name + "_trace"]]:
        for e in row:
            target = dict(A=0, S=2, L=32, B=1 if name == "empty" else 32)
            target["C"] = target["B"]
            assert e["rc"] == 0 and e["receipts"] == target[e["arm"]]
    trace = d[name + "_trace"]
    assert "".join(e["arm"] for e in trace) == plan[0]
    for e in trace:
        k, c, f = e["arm"], e["counts"], e["files"]
        assert c["flock_failed"] == 0 and c["getdents64"] == 8
        assert (c["flock"], c["rename"], f["storage-protection"]["read_calls"]) == {
            "A": (1, 4, 1), "C": (5, 6, 3)}.get(k, (4, 5, 3))
        assert f["history"]["write_B"] == e["history_B"]
        if name == "empty":
            assert "read_B" not in f["history"]
        else:
            assert f["history"]["read_B"] == e.get("previous_B", e["history_B"]) * (1 if k == "A" else 2)
        if k != "A":
            assert f["pending"]["read_B"] == 2 * f["pending"]["write_B"]
    aggregate([{e["arm"]: e for e in r} for r in d[name]],
              ["S", "L", "L-S"] if d is b else ["A", "B", "C", "B-A", "C-A", "C-B"], name)

assert tuple(r["order"] for r in b["busy"]) == ("AC", "CA") * 6
steps = [r["steps"] for r in b["busy"]]
for r in steps:
    assert [r[k]["rc"] for k in "ACD"] == [0, 75, 0]
    assert "receipts" not in r["A"] and "receipts" not in r["C"] and r["D"]["receipts"] == 1
t = a["contention"]
assert [t[k]["counts"]["flock_failed"] for k in ("busy_A", "busy_C", "drain")] == [1, 1, 0]
assert [t[k]["counts"]["rename"] for k in ("busy_A", "busy_C", "drain")] == [0, 2, 5]
assert t["drain"]["receipts"] == 1
aggregate(steps, ["A", "C", "D", "C+D"], "busy")
print(json.dumps(out, indent=2, sort_keys=True))
