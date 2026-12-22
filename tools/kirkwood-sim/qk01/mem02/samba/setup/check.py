# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate a single MEM-02 setup observation. Does not authorize a run."""
import json
from pathlib import Path
import subprocess
import sys

from ..net import check as net

require = net.require
METRICS = ("wall_ns", "cpu_ns")
TOP = ("start", "finish", "accept4_first", "accept4_repeat",
       "close_child_first", "close_child_repeat")
PARENTS = ("socket", "bind", "alg_set_key")


def validate(row, result, *, host=False):
    """Reuse the original geometry, integrity, budgets, provider and memory checks."""
    require(type(result) is dict and result.get("schema") == "mem02-s1-setup-v1", "schema")
    j = dict(result, schema="mem02-s1-net-v1")
    stages = j.pop("stages", None)
    loops = {m: j.pop("empty_loop_" + m, None) for m in METRICS}
    if host:
        net.check(row, j, "cbc-aes-aesni", "ecb-aes-aesni")
    else:
        net.validate(row, j)
    repeat = j["accept"] - 2
    expected = dict(start=1, finish=1, socket=2, bind=2, alg_set_key=2, close_parent=2,
                    accept4_first=2, accept4_repeat=repeat, close_child_first=2,
                    close_child_repeat=repeat, empty=256)
    require(type(stages) is dict and stages.keys() == expected.keys(), "stages")
    for slot, n in expected.items():
        bucket = stages[slot]
        require(type(bucket) is dict and set(bucket) == {"n", *METRICS} and
                all(type(v) is int and 0 <= v < 2**64 for v in bucket.values()) and
                bucket["n"] == n, slot)
    for m in METRICS:
        require(type(loops[m]) is int and stages["empty"][m] <= loops[m] < 2**64, "control")
        require(sum(stages[k][m] for k in PARENTS) <= stages["start"][m], "start nesting")
        require(stages["close_parent"][m] <= stages["finish"][m], "finish nesting")
        require(sum(stages[k][m] for k in TOP) <= j[m], "TX nesting")
    return True


def smoke(binary):
    for stage in net.SIZES:
        for variant in net.VARIANTS:
            argv = [variant, stage, "8"]
            result = json.loads(subprocess.check_output([binary, *argv], timeout=15))
            row = dict(argv=argv)
            validate(row, result, host=True)
            try:
                validate(row, result)
            except ValueError:
                pass
            else:
                raise ValueError("host accepted as H3")
            print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    smoke(Path(sys.argv[1]).resolve())
