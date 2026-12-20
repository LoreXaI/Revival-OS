"""Account for P1 only. A complete log requires an independent shape multiset."""
import argparse
import csv
from collections import Counter
import json
from pathlib import Path

MAX_DATA = 120 * 1024
STAGES = ("setup", "gather", "provider", "scatter", "cleanup")


def lengths(data_bytes):
    if data_bytes <= 0:
        raise ValueError("non-positive GET")
    n, tail = divmod(data_bytes, MAX_DATA)
    return [MAX_DATA + 80] * n + ([tail + 80] if tail else [])


def model(messages):
    if not messages or any(n <= 80 or n > MAX_DATA + 80 for n in messages):
        raise ValueError("not a P1 READ")
    count = len(messages)
    return dict(data_B=sum(messages)-80*count, calls=count, copies_B=2*sum(messages),
                aad_B=32*count, realloc_stock=3*count, realloc_p1=count,
                wipe_p1_B=sum(messages)+16*count)


def reduce_log(rows, expected, mode):
    """Single fresh worker, healthy GETs only. Reject partial/fallback mixes."""
    if mode not in {"stock", "reuse"} or not expected:
        raise ValueError("mode or empty input")
    messages = []
    calls = []
    for i, row in enumerate(rows):
        if len(row) != 15 or row[2] != "0":
            raise ValueError("incomplete or failed call")
        route = mode if i or mode == "stock" else "new"
        if row[0] != route:
            raise ValueError("route or unexpected worker change")
        messages.append(int(row[1]))
        samples = list(zip(map(int, row[3::2]), map(int, row[4::2])))
        if mode == "stock":
            if samples[1:5] != [(0, 0)] * 4:
                raise ValueError("unexpected stock samples")
            samples = [samples[0], samples[-1]]
        if any(cpu <= 0 or minor < 0 for cpu, minor in samples):
            raise ValueError("missing counter")
        if any(c < a or d < b for (a,b), (c,d) in zip(samples, samples[1:])):
            raise ValueError("counter decreased")
        deltas = {"total": [j-x for x,j in zip(samples[0], samples[-1])]}
        if mode == "reuse":
            for name, a, b in zip(STAGES, samples, samples[1:]):
                deltas[name] = [j-x for x,j in zip(a,b)]
        calls.append(deltas)
    if Counter(messages) != Counter(expected):
        raise ValueError("READ multiset mismatch")
    totals = {key: [sum(c[key][j] for c in calls) for j in (0,1)] for key in calls[0]}
    return {"model": model(messages), "route": mode, "first": calls[0],
            "sum_cpu_ns_minflt": totals}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log", type=Path)
    p.add_argument("--mode", choices=["stock","reuse"])
    p.add_argument("--get", type=int, nargs="+", help="complete GET lengths in bytes")
    args = p.parse_args()
    if args.log or args.mode or args.get:
        if not (args.log and args.mode and args.get):
            p.error("require --log, --mode and --get")
        expected = [n for size in args.get for n in lengths(size)]
        with args.log.open(newline="") as stream:
            print(json.dumps(reduce_log(csv.reader(stream), expected, args.mode), indent=2))
    else:
        for size, count in [(MAX_DATA,1),(MAX_DATA,29),(16<<20,1),(16<<20,3)]:
            print(size, count, model(lengths(size)*count))
