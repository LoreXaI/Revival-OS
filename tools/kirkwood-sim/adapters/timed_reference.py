# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the phase-5 callback without concurrent arrivals against the r4 C fixtures."""
import argparse
from collections import Counter
from copy import copy
from itertools import zip_longest
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from adapters import eth_reference as ref
from devices.mac import Mac
from devices.timed_mac import poll_steps


def isolated(mac, budget, **fault):
    """Compare every field of the historical model and account all CPU costs."""
    control = copy(mac)
    expected = control.poll(budget, **fault)
    steps = poll_steps(mac, budget, **fault)
    counts = Counter()
    while True:
        try:
            op, units = next(steps)
        except StopIteration as stop:
            actual = stop.value
            break
        if units:
            counts[op] += units
    costs = dict(poll_base=1, tx_lock=expected["tx_calls"], tx_desc=expected["tx"],
                 rx_frame=expected["rx"], refill_attempt=expected["attempts"],
                 refill_publish=expected["refill"], collect=expected["collections"],
                 rearm=expected["rearm"])
    if actual != expected or vars(control) != vars(mac) or counts != Counter(costs):
        raise ValueError(f"{mac.stage} phase 4 divergence: {actual}, {expected}, {counts}, {costs}")
    return actual


def timed_rows(stage, credit, jobs):
    for case, (budget, tx, rx, debt, raw, add_tx, add_rx, repeats, fault) in enumerate(jobs):
        mac = Mac(stage, credit, holes=debt)
        mac.arrive(tx, 0 if raw else rx)
        if not mac.irq():
            raise ValueError(f"unscheduled fixture {case}")
        if raw:
            mac.arrive(rx=rx)
        for turn in range(1, 513):
            if mac.timer:
                mac.retry()
            if 1 < turn <= repeats + 1:
                mac.arrive(add_tx, add_rx)
            d = isolated(mac, budget, fail_at=fault if fault and turn == 1 else None)
            yield (turn, d["returned"], d["tx"], d["rx"], d["refill"], d["attempts"],
                   d["complete"], d["completed"], d["rearm"], mac.holes,
                   mac.work_tx, mac.work_rx, mac.work_refill, mac.timer, mac.oom,
                   d["rx_ack"], mac.raw_rx)
            if not mac.timer and not mac.scheduled:
                break
        else:
            raise RuntimeError(f"fixture {case} failed to drain")
        if turn <= repeats or mac.tx_drops + mac.rx_drops or any(mac.pending().values()):
            raise RuntimeError(f"incomplete fixture {case}")


def verify(tree=None, repo=ref.HERE.parents[2]):
    expected = json.loads(ref.FROZEN.read_bytes())
    total = 0
    with TemporaryDirectory() as work:
        tmp = Path(work)
        if tree:
            eth = ref.materialize(tmp, repo, tree)
            api, sources = ref.extract(eth, tree, tmp)
        for stage, credit in ref.VARIANTS:
            key = f"{stage}-{credit}"
            cases = list(ref.workloads(stage, credit))
            predicted = ref.encode(timed_rows(stage, credit, cases))
            if tree:
                probe = ref.compile_probe(api, eth, tmp, stage, sources[stage], credit)
                native = subprocess.check_output([probe], input=ref.encode(cases), timeout=30)
                if native != predicted:
                    for i, (a, b) in enumerate(zip_longest(native.splitlines(),
                                                            predicted.splitlines()), 1):
                        if a != b:
                            raise ValueError(f"{key} callback {i}: C {a!r}, timed {b!r}")
            summary = ref.summary(predicted)
            if summary != expected[key]:
                raise ValueError(f"{key} differs from stored C trace")
            total += summary["callbacks"]
    return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, help="stock r4 Linux 6.12.119 tree")
    parser.add_argument("--repo", type=Path, default=ref.HERE.parents[2])
    args = parser.parse_args()
    if args.tree:
        os.environ.setdefault("ASAN_OPTIONS", "detect_leaks=0")
    count = verify(args.tree, args.repo)
    mode = "native + frozen" if args.tree else "frozen"
    print(f"{count} callbacks, {len(ref.VARIANTS)} variants, phase 4 + {mode} C OK")
