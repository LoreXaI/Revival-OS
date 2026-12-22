# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a prospective isolated MEM-02 diagnostic plan, or summarize reviewed rows."""
import argparse
import json
from pathlib import Path
from statistics import median

from mem02.samba.net import check as net
from mem02.samba.setup import check as setup
from .utility import read

PIN = "7b38a4075ac4eaf1a316caa93b98c8cc82c70de5b75bb325c9034d38c5ae491f"


def schedule():
    offsets = read("qk01/mem-v1/net.json", PIN)["offsets"]
    if offsets != [56] * 7:
        raise ValueError("unexpected MEM-02 residues")
    steps = []
    for shape in ("edge", "padded"):
        steps.append(dict(id=shape, probe="setup", argv=["stock", shape, str(offsets[0])]))
    for i, offset in enumerate(offsets, start=1):
        order = ("net", "setup") if i % 2 else ("setup", "net")
        for probe in order:
            steps.append(dict(id=f"{i}-{probe}", probe=probe,
                              argv=["stock", "residue" if i == 7 else "full", str(offset)]))
    return dict(schema="mem02-s1-setup-plan-v1", source_sha256=PIN, steps=steps,
                authorizes_load=False, fit_allowed=False)


def summarize(rows):
    """Checked diagnostic accounting only. Operator must verify provenance and guard receipts."""
    steps = schedule()["steps"]
    if not isinstance(rows, list) or len(rows) != len(steps):
        raise ValueError("one complete plan required")
    prev = 0
    by_id = {}
    for step, row in zip(steps, rows):
        if not isinstance(row, dict) or set(row) != {"id", "result"} or row["id"] != step["id"]:
            raise ValueError("missing, reordered or duplicate row")
        result = row["result"]
        (setup if step["probe"] == "setup" else net).validate(step, result)
        if result["start_ns"] <= prev:
            raise ValueError("shared monotonic clock and sequential rows required")
        prev = result["end_ns"]
        by_id[step["id"]] = result
    paired = [(by_id[f"{i}-net"], by_id[f"{i}-setup"]) for i in range(1, 8)]
    totals = {}
    for op in paired[0][1]["stages"]:
        totals[op] = {field: sum(r["stages"][op][field] for _, r in paired)
                      for field in ("n", "cpu_ns", "wall_ns")}
    if any(totals[k]["n"] != 832 for k in ("accept4_repeat", "close_child_repeat")):
        raise ValueError("unexpected number of repeated operations")
    differences = {}
    for key in ("cpu_ns", "wall_ns"):
        ds = [m[key] - ref[key] for ref, m in paired]
        differences[key] = dict(setup_minus_net=ds, full_median=median(ds[:6]), residue=ds[6],
                                 repeated_pair_total=sum(totals[k][key] for k in
                                                         ("accept4_repeat", "close_child_repeat")),
                                 empty_loop_total=sum(m["empty_loop_" + key] for _, m in paired))
    return dict(schema="mem02-s1-setup-reduction-v1", inclusive_stages=totals, metrics=differences,
                same_workspace_mod64=[m["blocks_mod64"] == ref["blocks_mod64"] for ref, m in paired],
                performance_gain=None, fit_allowed=False, authorizes_load=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rows", type=Path, help="ordered diagnostic JSON array with id and result")
    args = cli.parse_args()
    output = schedule() if args.rows is None else summarize(json.loads(args.rows.read_text()))
    print(json.dumps(output, sort_keys=True, indent=2))
