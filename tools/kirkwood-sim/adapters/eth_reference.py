# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the MAC callback stream with a frozen digest or fresh Linux extracts."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

from devices.mac import CREDITS, Mac

HERE = Path(__file__).resolve().parent
BASE = "3d40776c54bf49a00fc706f52dc1fc9c4d3e793c"
ETH = "docs/evidence/v1.91-rc1/tools/ethernet"
FROZEN = HERE / "eth_expected.json"
INPUTS = HERE / "eth_inputs.json"
VARIANTS = [("r4", 64)] + list(itertools.product(("c1", "c2", "c3"), CREDITS))


def workloads(stage, credit):
    # budget, tx, rx, initial debt, late RX, added TX/RX, repetitions, fault
    yield 64, 63, 40, 0, 0, 0, 0, 0, 0
    yield 64, 0, 128, 0, 0, 0, 0, 0, 0
    yield 64, credit + 1, 1, 0, 1, credit, 0, 32, 0
    continuous = stage in ("c2", "c3")
    for debt in range(65):
        yield 64, 0, 64, debt, 0, 0, 64 if continuous else 0, 7 if continuous else 0, 0
    for budget, tx, rx, fault in itertools.product(
            (8, 63, 64), (0, 16, 63, 64, 129), (1, 16, 64), (0, 1, 16, 64, 65)):
        yield budget, tx, rx, 64, 0, 0, 0, 0, fault


def raw_wait(stage, horizon, interval_ns):
    """Time the original 65 + 32*64 TX fixture on a fixed synthetic poll cadence."""
    if type(interval_ns) is not int or interval_ns < 0 or type(horizon) is not int or horizon < 1:
        raise ValueError("invalid virtual clock or horizon")
    mac = Mac(stage, 64)
    mac.arrive(tx=65)
    mac.irq()
    mac.arrive(rx=1)
    for turn in range(1, horizon + 1):
        if mac.poll()["rx_ack"]:
            return dict(first_ack=turn, waited_polls=turn - 1,
                        wait_ns=(turn - 1) * interval_ns, censored=False)
        if turn <= 32:
            mac.arrive(tx=64)
    return dict(first_ack=None, waited_polls=horizon,
                wait_ns=horizon * interval_ns, censored=True)


def model(stage, credit, jobs):
    for budget, tx, rx, holes, raw, more_tx, more_rx, repeat, fault in jobs:
        mac = Mac(stage, credit, holes=holes)
        mac.arrive(tx, 0 if raw else rx)
        if not mac.irq():
            raise ValueError("fixture failed to schedule")
        if raw:
            mac.arrive(rx=rx)
        for turn in range(1, 513):
            if mac.timer:
                mac.retry()
            if 1 < turn <= repeat + 1:
                mac.arrive(more_tx, more_rx)
            d = mac.poll(budget, fail_at=fault or None)
            fault = 0
            yield (turn, d["returned"], d["tx"], d["rx"], d["refill"], d["attempts"],
                   d["complete"], d["completed"], d["rearm"], mac.holes,
                   mac.work_tx, mac.work_rx, mac.work_refill, mac.timer, mac.oom,
                   d["rx_ack"], mac.raw_rx)
            if not mac.scheduled and not mac.timer:
                break
        else:
            raise RuntimeError("model failed to drain")
        if turn <= repeat or mac.tx_drops + mac.rx_drops or any(mac.pending().values()):
            raise RuntimeError("incomplete workload")


def encode(rows):
    return "".join(" ".join(str(int(v)) for v in row) + "\n" for row in rows).encode()


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def summary(stream):
    return {"callbacks": len(stream.splitlines()), "sha256": fingerprint(stream)}


def verify():
    expected = json.loads(FROZEN.read_text())
    for stage, credit in VARIANTS:
        key = f"{stage}-{credit}"
        if summary(encode(model(stage, credit, workloads(stage, credit)))) != expected[key]:
            raise ValueError(f"{key} diverged from compiled C")


def materialize(tmp, repo, tree):
    inputs = json.loads(INPUTS.read_text())
    if inputs["commit"] != BASE:
        raise ValueError("reference commit changed")
    for kind, root in (("linux", tree), ("revival", tmp)):
        for path, digest in inputs[kind].items():
            dest = root / path
            if kind == "revival":
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(subprocess.check_output(
                    ["git", "-C", repo, "show", f"{BASE}:{path}"]))
            if fingerprint(dest.read_bytes()) != digest:
                raise ValueError(f"source mismatch: {path}")
    return tmp / ETH


def suites(eth, tree):
    for name in ("c1", "c2", "c3", "c0"):
        subprocess.run([sys.executable, "-B", eth / name / "check.py", tree], check=True)
    subprocess.run([sys.executable, "-B", eth / "guard/test_guard.py"], check=True)
    subprocess.run([sys.executable, "-B", eth / "compare-poll-work.py", "--tree", tree],
                   check=True)


def extract(eth, tree, tmp):
    c3 = runpy.run_path(str(eth / "c3/check.py"))
    api = c3["C2"]
    api["write_core"](tree, tmp)
    r4, c1, c2 = api["apply_c2"](tree, tmp)
    subprocess.run(["patch", "--fuzz=0", "--batch", "--forward", "-p1", "-i", c3["PATCH"]],
                   cwd=tmp, check=True)
    c3 = api["BASE"]["checked"](
        (tmp / api["DRIVER"]).read_text(),
        "2e93e4b77d3f3b4edcf6119ed4cb7398e411f486b90d35ad2707f4e1a73bf61b", "C3")
    return api, {"r4": r4, "c1": c1, "c2": c2, "c3": c3}


def compile_probe(api, eth, tmp, stage, source, credit):
    if stage != "r4":
        token = "TX_CREDIT = 64,"
        if source.count(token) != 1:
            raise ValueError("credit declaration changed")
        source = source.replace(token, f"TX_CREDIT = {credit},")
    api["prepare_headers"](source, tmp)
    # Restore the historical C1 completion assertion when refill consumes budget.
    if stage in ("r4", "c1"):
        host = tmp / "host.h"
        token = " - rx_start + initial +"
        text = host.read_text()
        if text.count(token) != 1:
            raise ValueError("completion harness changed")
        host.write_text(text.replace(token, " - rx_start + refs - ref_start + initial +"))
    binary = tmp / "probe"
    subprocess.run([*api["BASE"]["CC"], "-Wno-unused-function", f"-DC1={int(stage != 'r4')}",
                    "-I", tmp, "-I", eth / "c2", HERE / "eth_probe.c", "-o", binary],
                   check=True)
    return binary


def compare(args):
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        eth = materialize(tmp, args.repo, args.tree)
        if args.suites:
            suites(eth, args.tree)
        api, sources = extract(eth, args.tree, tmp)
        results = {}
        for stage, credit in VARIANTS:
            key = f"{stage}-{credit}"
            binary = compile_probe(api, eth, tmp, stage, sources[stage], credit)
            observed = subprocess.check_output([binary], input=encode(workloads(stage, credit)),
                                               timeout=30)
            predicted = encode(model(stage, credit, workloads(stage, credit)))
            if observed != predicted:
                for i, (a, b) in enumerate(itertools.zip_longest(
                        observed.splitlines(), predicted.splitlines()), 1):
                    if a != b:
                        raise ValueError(f"{key} callback {i}: C {a!r}, model {b!r}")
            results[key] = summary(observed)
            print(key, results[key], flush=True)
        if args.record:
            FROZEN.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
        elif results != json.loads(FROZEN.read_text()):
            raise ValueError("frozen C results changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, help="stock r4 Linux 6.12.119 tree")
    parser.add_argument("--repo", type=Path, default=HERE.parents[2])
    parser.add_argument("--suites", action="store_true", help="also run six original suites")
    parser.add_argument("--record", action="store_true", help="write verified C results")
    options = parser.parse_args()
    if options.tree:
        os.environ.setdefault("ASAN_OPTIONS", "detect_leaks=0")
        compare(options)
    elif options.suites or options.record:
        parser.error("--tree is required")
    else:
        verify()
        print("MAC: 13 variants match frozen C traces")
        for horizon in (32, 34):
            print("C2-64 late RX", raw_wait("c2", horizon, 10_000))
