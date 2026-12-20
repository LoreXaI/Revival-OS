# SPDX-License-Identifier: GPL-3.0-or-later
"""Check all 384 C2 credit tuples against the same compiled Linux extracts."""
import argparse
from collections import Counter
import hashlib
from itertools import product, zip_longest
import json
from pathlib import Path
import tempfile
from typing import NamedTuple

from .host import HERE, LAB, compile_host, execute, ref
from ml02.engine import BASE, GRID, poll_steps

AXIS = (8, 16, 24, 32, 48, 64, 96, 128)
EXPECTED = tuple(product(AXIS, AXIS[:6], AXIS))
FIELDS = ("turn", "ret", "tx", "rx", "refill", "attempts", "complete", "completed",
          "rearm", "holes", "work_tx", "work_rx", "work_refill", "timer", "oom",
          "raw_rx", "raw_tx", "scheduled", "missed", "masked")


class Case(NamedTuple):
    budget: int
    tx: int
    rx: int
    holes: int = 0
    raw: int = 0
    missed: int = 0
    fault: int = 0


def cases(credits):
    t, r, f = credits
    for offset in (-1, 0, 1):
        yield Case(64, t + offset, 0)
        yield Case(64, 0, r + offset)
        # At 128 no higher debt fits the RX ring. Exercise a full ring instead.
        if f + offset <= 128:
            yield Case(64, 1, 0, f + offset)
    for budget in (0, 1, 7, 16, 63, 64):
        yield Case(budget, t + 1, r + 1, 16)
    yield Case(64, 512, 1, raw=1)
    yield Case(64, 1, 1, missed=1)
    yield Case(64, 1, 128)
    yield Case(64, t + 1, r, 128 - r, raw=1, missed=1)
    for pos in sorted({1, 16, f, f + 1}):
        yield Case(64, 1, 0, 128, fault=pos)
    yield Case(64, t, r, 128 - r, fault=1)
    yield Case(7, t, 8, 120, fault=f)


def callback(mac, budget, credits, fault=0):
    gen = poll_steps(mac, budget, credits=credits, fail_at=fault or None)
    while True:
        try:
            next(gen)
        except StopIteration as stop:
            return stop.value


def replay(c, credits):
    mac = ref.Mac("c2", 64, holes=c.holes)
    mac.arrive(c.tx, 0 if c.raw else c.rx)
    if not mac.irq():
        raise ValueError("no initial IRQ")
    if c.raw:
        mac.arrive(rx=c.rx)
    if c.missed:
        mac._schedule()
    for turn in range(1, 513):
        if mac.timer:
            mac.retry()
        budget = c.budget if turn == 1 or c.budget else 64
        d = callback(mac, budget, credits, c.fault if turn == 1 else 0)
        if (d["stalled"] or d["drops"] or d["tx"] > credits[0]
                or d["rx"] > min(budget, credits[1]) or d["attempts"] > credits[2]
                or (budget == 0 and (d["tx"] or d["attempts"] or d["complete"]))
                or (d["returned"] == budget and (d["complete"] or not mac.scheduled))):
            raise ValueError(("invalid callback", c, credits, turn, d))
        yield tuple(map(int, (turn, d["returned"], d["tx"], d["rx"], d["refill"],
                              d["attempts"], d["complete"], d["completed"], d["rearm"],
                              mac.holes, mac.work_tx, mac.work_rx, mac.work_refill, mac.timer,
                              mac.oom, mac.raw_rx, mac.raw_tx, mac.scheduled, mac.missed, mac.masked)))
        if not mac.scheduled and not mac.timer:
            break
    else:
        raise ValueError(("no drain", c, credits))
    if any(mac.pending().values()) or mac.masked or mac.line or mac.tx_drops or mac.rx_drops:
        raise ValueError(("undrained", c, credits))


def compare(binary, credits, fixtures, digest):
    """Use identical jobs twice, first original C2, then the host variant."""
    stream = execute(binary, ((original, *credits, *c)
                              for c in fixtures for original in (1, 0)))
    digest.update(stream)
    lines = iter(stream.splitlines())
    counts = Counter()
    for c in fixtures:
        traces = []
        for policy in (BASE, credits):
            observed = []
            for expected in replay(c, policy):
                row = tuple(map(int, next(lines, b"").split()))
                if row != expected:
                    fields = {k: (a, b) for k, a, b in zip_longest(FIELDS, row, expected) if a != b}
                    raise ValueError(f"{c} {policy} turn={expected[0]} C vs engine {fields}")
                observed.append(row)
            traces.append(observed)
        original, candidate = traces
        changes = sum(a != b for a, b in zip_longest(original, candidate))
        if credits == BASE and changes:
            raise ValueError("nominal budget changed C2")
        counts.update(cases=1, changed_cases=int(changes > 0),
                      changed_turns=changes, original_callbacks=len(original),
                      candidate_callbacks=len(candidate),
                      zero_calls=int(c.budget == 0),
                      oom_calls=sum(t[14] for t in candidate),
                      missed_calls=sum(t[6] - t[7] for t in candidate),
                      timer_calls=sum(t[13] for t in candidate))
    if next(lines, None) is not None:
        raise ValueError("unexpected extra callbacks")
    return counts


def audit(binary):
    if tuple(GRID) != EXPECTED or BASE != (64, 64, 64):
        raise ValueError("unexpected engine grid")
    legacy = ref.summary(execute(binary, ref.workloads("c2", 64), legacy=True))
    if legacy != json.loads(ref.FROZEN.read_text())["c2-64"]:
        raise ValueError("historical probe changed")
    digest = hashlib.sha256()
    totals = Counter()
    changed = []
    for credits in EXPECTED:
        result = compare(binary, credits, list(cases(credits)), digest)
        totals.update(result)
        if result["changed_cases"]:
            changed.append(credits)
    if len(changed) != len(EXPECTED)-1:
        raise ValueError("a policy lacked a distinguishing witness")
    # Outside the experiment. Stock C2 has no cap independent of the caller.
    probe = Case(65, 0, 65)
    original, capped = (execute(binary, [(mode, *BASE, *probe)]) for mode in (1, 0))
    first = [int(s.splitlines()[0].split()[3]) for s in (original, capped)]
    if first != [65, 64] or capped != ref.encode(replay(probe, BASE)):
        raise ValueError("unexpected behavior beyond weight 64")
    return dict(schema="ml02-c2-reference-v1", source_kind="host_extract",
                credit_tuples=len(EXPECTED), distinguishable=len(changed), fields=FIELDS,
                summary=dict(totals), callbacks_sha256=digest.hexdigest(),
                historical_c2=legacy, above_weight_first_rx=first)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", required=True, type=Path)
    parser.add_argument("--repo", type=Path, default=LAB.parents[1])
    parser.add_argument("--out", type=Path, help="new external directory for report.json")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        binary, source = compile_host(Path(work), args.tree, args.repo)
        report = audit(binary)
    inputs = [HERE/name for name in ("__main__.py", "host.py", "callbacks.h")]
    inputs += [HERE.parent/"engine.py", ref.HERE/"eth_probe.c", ref.HERE/"eth_reference.py", ref.INPUTS,
               LAB/"devices/mac.py", LAB/"devices/timed_mac.py"]
    source.update({p.name: ref.fingerprint(p.read_bytes()) for p in inputs})
    report.update(source=source, fixture_commit=ref.BASE)
    content = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out/"report.json").write_text(content)
    print(content, end="")


if __name__ == "__main__":
    main()
