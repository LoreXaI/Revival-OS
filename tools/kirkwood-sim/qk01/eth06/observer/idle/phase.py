# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay guest service activity at integer-second offsets, without fitting H3."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import struct

from .reduce import NS, TARGETS, analyze, digest, require

TRACES = "0107c78e7c81b3332f01645cc9582be7e6f02e0dd59751e2ecf1b5e47caf6c01"
CASES = ("auto-full", "full", "full2", "without-web", "without-torrent",
         "skip-storage-events", "skip-storage-health", "no-sampler")
METRICS = ("tasks", "runtime_ns")
WEB = {"web", "tls"}
PAIR = {"storage", "events"}


def extract(folder, case):
    """Private files in. Keep only guest service counts and runtime increments."""
    checked = analyze(folder, case["mask"], detailed=True)
    for key in ("trace_sha256", "console_sha256", "marker_ns", "windows"):
        require(checked[key] == case[key], key)
    console = (folder / "console").read_bytes()
    raw = (folder / "events").read_bytes()
    require(digest(raw) == case["trace_sha256"] and
            digest(console) == case["console_sha256"], "changed trace")
    text = console.decode(errors="replace").replace("\r", "")
    start = int(re.search(r"^MARK open (\d+) ", text, re.M)[1])
    end = start + checked["marker_ns"][-1]
    roots = {int(p): name for name, p in re.findall(r"^ROOT (\w+) (\d+)$", text, re.M)}
    parents = {}
    images = defaultdict(list)

    def records():
        return struct.iter_unpack("<QQII24s", raw)

    for _, value, tid, code, name in records():
        if chr(code) in "FT":
            parents[tid] = value
        elif code == ord("E"):
            images[tid].append(name.partition(b"\0")[0].decode("ascii"))
    # Apply the same lifetime attribution as idle-v1, including children
    # created before their final exec and the separate cron_health tree.
    role = roots.copy()
    family, calls = {}, {}
    for tid, parent in parents.items():
        if tid in roots:
            continue
        service = role.get(parent, "other")
        for image in images[tid]:
            if image == "revival-storage-health":
                service = "cron_health" if service == "cron" else "storage"
                family[tid] = tid
                calls[tid] = dict(origin=service, tasks=0, with_exec=0, execs=0,
                                  flock_rc=[], runtime_ns=0, probe_tree_ns=0,
                                  no_exec_ns=0, images=Counter())
            else:
                service = TARGETS.get(image, service)
        role[tid] = service
        if parent in family:
            family[tid] = family[parent]

    runtime = {k: [0] * 300 for k in case["windows"]["300"]}
    last = {}
    largest_delta = 0
    opened = set()
    for t, value, tid, code, _ in records():
        if chr(code) in "FT":
            last[tid] = 0
            if tid in family and start < t <= end:
                call = calls[family[tid]]
                if tid == family[tid]:
                    call["start_ns"] = t - start
                require("start_ns" in call, "incomplete invocation")
                call["tasks"] += 1
                call["with_exec"] += bool(images[tid])
                call["execs"] += len(images[tid])
                call["images"].update(images[tid])
                opened.add(tid)
        if code == ord("X") and tid in opened:
            require(t <= end, "open task")
            if "flock" in images[tid]:
                call = calls[family[tid]]
                call["flock_rc"].append(value // 256)
            opened.remove(tid)
        if code != ord("S"):
            continue
        delta = value - last.get(tid, value)
        last[tid] = value
        if start < t <= end:
            bucket = min(299, (t - start) // NS)
            runtime[role.get(tid, "other")][bucket] += delta
            largest_delta = max(largest_delta, delta)
            if tid in family and "start_ns" in calls[family[tid]]:
                call = calls[family[tid]]
                call["runtime_ns"] += delta
                if "smartctl" in images[tid]:
                    call["probe_tree_ns"] += delta
                if not images[tid]:
                    call["no_exec_ns"] += delta
    require(not opened, "truncated family")
    require(checked["birth_bins"] == case.get("birth_bins", checked["birth_bins"]), "births")
    invocations = [c for c in calls.values() if "start_ns" in c]
    return dict(health=invocations, tasks=checked["birth_bins"], runtime_ns=runtime,
                largest_switch_delta_ns=largest_delta, elapsed_ns=end-start)


def check(series, case):
    expected = case["windows"]["300"]
    require(series["elapsed_ns"] == case["marker_ns"][-1], "duration")
    require(set(series["runtime_ns"]) == set(expected), "services")
    require(set(series["tasks"]) == {k for k, v in expected.items() if sum(v[:2])}, "birth roles")
    for key in METRICS:
        for name, bins in series[key].items():
            require(len(bins) == 300 and all(type(x) is int and x >= 0 for x in bins), "bins")
            ref = expected[name]
            require(sum(bins) == (ref[5] if key == "runtime_ns" else sum(ref[:2])), "total")
    for role in ("storage", "cron_health"):
        group = [c for c in series["health"] if c["origin"] == role]
        reference = expected.get(role, [0] * 6)
        for key, index in (("runtime_ns", 5), ("execs", 2), ("tasks", 0)):
            require(sum(c[key] for c in group) == reference[index], "health attribution")
        for c in group:
            require(sum(c["images"].values()) == c["execs"] and
                    0 <= c["with_exec"] <= min(c["tasks"], c["execs"]), "exec counts")
    if "birth_bins" in case:
        require(series["tasks"] == case["birth_bins"], "original births")


def windows(bins, offset=0):
    """Complete pairs only. No padding or wrap-around."""
    require(type(offset) is int and 0 <= offset < 30, "offset")
    return [sum(bins[i:i+15]) for begin in range(offset, len(bins)-29, 30)
            for i in (begin, begin+15)]


def contrast(values):
    second_minus_first = [b-a for a, b in zip(values[::2], values[1::2])]
    return [len(second_minus_first), sum(x > 0 for x in second_minus_first),
            sum(x == 0 for x in second_minus_first), sum(second_minus_first)]


def describe(series):
    result = {}
    for key in METRICS:
        data = series[key]
        roles = data.keys() - WEB
        groups = {"ex_web": roles, "pair_only": roles & PAIR,
                  "residual": roles - PAIR, "all": set(data)}
        groups.update({name: {name} for name in ("storage", "events", "cron_health", "thermal")})
        grid = {name: [sum(row[i] for k, row in data.items() if k in members)
                       for i in range(300)] for name, members in groups.items()}
        result[key] = dict(by_service={k: windows(v) for k, v in data.items()},
                           phase0={k: windows(v) for k, v in grid.items()},
                           contrasts={k: [contrast(windows(v, i)) for i in range(30)]
                                      for k, v in grid.items()})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--private", nargs=2, type=Path, metavar=("STANDARD", "AUTO"))
    source.add_argument("--seconds", type=Path)
    args = parser.parse_args()
    traces = args.traces.read_bytes()
    require(digest(traces) == TRACES, "unexpected idle-v1")
    cases = json.loads(traces)["cases"]
    if args.private:
        standard, auto = args.private
        rows = {name: extract(auto / "full" if name == "auto-full" else standard / name,
                              cases[name]) for name in CASES}
    else:
        rows = json.loads(args.seconds.read_bytes())
    require(set(rows) == set(CASES), "case set")
    for name in CASES:
        check(rows[name], cases[name])
    if args.seconds:
        rows = dict(physical=False, fit_allowed=False, window_s=15,
                    offsets_s=list(range(30)),
                    contrast_fields=["pairs", "second_higher", "ties", "sum_second_minus_first"],
                    cases={name: describe(rows[name]) for name in CASES})
    print(json.dumps(rows, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
