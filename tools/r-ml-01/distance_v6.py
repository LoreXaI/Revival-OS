"""Recompute drain-to-drain distances using only the archived V6 sample.

Run python3 -B tools/r-ml-01/distance_v6.py. Each row is a phase within a
boot. No pairing across phases. An interval needs two consecutive producer
returns (E6) inside the reader window, not just two zeros or wakeups.
Positions count admitted 64 KiB logical units, not disk commands.
Only RESUME and RAMP have both timed returns and a native D2/D4 control.
"""
from bisect import bisect_right
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median


SOURCE = Path(__file__).resolve().parents[2] / "wiki/docs/testing/evidence/raid1-opt-01/v6/samples.json"
PIN = "194d6af3562885e2b8da93c2e63f701d330618644995b7cf18a065d7c9af4c23"


def require(condition, why):
    if not condition:
        raise ValueError(why)


def summarize(pairs):
    gaps = [b["index"] - a["index"] for a, b in pairs]
    times = [b["resume"] - a["resume"] for a, b in pairs]
    return dict(n=len(gaps), blocks=Counter(gaps), median_blocks=median(gaps) if gaps else None,
                median_ns=median(times) if times else None,
                first_detector=Counter(a["to_detector_blocks"] for a, _ in pairs),
                drained_at_first=sum(a["detector_ns"] == b["drain_ns"] for a, b in pairs))


def chain(io, pairs):
    """For adjacent E6s, follow the *same* outstanding read through verification.

    The E6..E7 action includes the poll and possible yield. Count an exact
    handoff chain only if read i already completed in software at E6,
    returns to the application, is verified, then read i+1 is submitted
    before E7. Never infer that a later drain was caused by this submit.
    """
    returns, done = io["read_return"], io["complete"]
    delivered, submit = io["delivery"], io["submit"]
    result = Counter()
    for a, b in pairs:
        t = a["resume"]
        i = bisect_right(returns, t)
        result["switched"] += a["switch_in_action"] > 0
        if i >= len(done) or done[i] > t:
            result["not_after_endio"] += 1
            continue
        result["after_endio"] += 1
        if i + 1 == len(returns):
            result["terminal_read"] += 1
            continue
        require(t < returns[i] <= delivered[i] <= submit[i+1], "serial reader order")
        result["read_return_in_action"] += returns[i] < a["release"]
        result["new_submit_before_next_drain"] += submit[i+1] < b["drain_ns"]
        if submit[i+1] < a["release"]:
            result["chain"] += 1
            result["chain_with_switch"] += a["switch_in_action"] > 0
            result["chain_at_four"] += b["index"] - a["index"] == 4
            result["chain_then_yield"] += b["poll"] == 0
    return dict(result)


def reader_proxy(io, previous, current):
    # A serial reader only. Unlike the 0009 sectors baseline, D looks back
    # to the previous restart, not the current drain. E6 approximates the
    # snapshot. This is not a measurement of the extended decision state.
    if previous is None:
        return "missing_prior"
    t = current["resume"]
    then = bisect_right(io["complete"], previous["resume"])
    now = bisect_right(io["complete"], t)
    incoming = bisect_right(io["submit"], t)
    require(then <= now <= incoming <= now + 1, "reader accounting")
    return "new_or_pending" if now != then or incoming != now else "no_new_or_pending"


def reduce_phase(columns, row):
    events = [dict(zip(columns, e, strict=True)) for e in row["events"]]
    require(len(events) == row["at_drain"], "incomplete drains")
    start, end = row["ready_ns"], row["finish_ns"]
    for e in events:
        require(e["drain_ns"] <= e["zero"] <= e["resume"] <= e["release"]
                <= e["next_call_ns"], "timestamp order")
        require(0 < e["index"] < 1023 and not e["index"] % 2, "logical slot")
    for a, b in zip(events, events[1:]):
        require(a["next_call_ns"] <= b["drain_ns"] and b["index"] > a["index"],
                "drain sequence")
    begin = bisect_right([e["resume"] for e in events], start)
    inside = [i for i, e in enumerate(events) if start < e["resume"] < end]
    require(inside and inside == list(range(begin, inside[-1]+1)), "reader window")
    pairs = [(events[i], events[i+1]) for i in inside[:-1]]
    floor = 2 if row["post"] == 3 else row["depth"]
    for a, b in pairs:
        require(floor <= a["to_detector_blocks"] <= b["index"] - a["index"]
                and a["detector_ns"] <= b["drain_ns"], "gate vs next drain")
    last = inside[-1]
    result = dict(depth=row["depth"], post=row["post"], regulator=row["policy"],
                  limit_KiB_s=row["limit"], returns=len(inside),
                  before_window=begin, after_window=len(events)-last-1,
                  right_edge="later_return_outside_reader" if last+1 < len(events)
                  else "no_later_return_in_check", all_pairs=summarize(pairs))
    if row["post"] == 4:
        io = row["ordinary"]
        require(all(events[i]["poll"] in (0, 1) for i in inside), "new decision state")
        result["right_edge_poll"] = events[last]["poll"]
        for bit, name in ((0, "yield_requested"), (1, "no_yield")):
            group = [(a, b) for a, b in pairs if a["poll"] == bit]
            result[name] = dict(**summarize(group), sequence=chain(io, group))
        proxy = {}
        for i in inside[:-1]:
            a = events[i]
            if a["poll"] == 0:
                flag = reader_proxy(io, events[i-1] if i else None, a)
                proxy.setdefault(flag, []).append((a, events[i+1]))
        result["reader_proxy_with_yield"] = {key: summarize(v) for key, v in proxy.items()}
    return result


def report():
    raw = SOURCE.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PIN, "v6 SHA-256")
    data = json.loads(raw)
    output = []
    for series in ("resume", "ramp"):
        for boot in data["series"][series]:
            for row in boot["rows"]:
                if row["probe"] and row["post"] in (0, 3, 4):
                    output.append(dict(series=series, tag=boot["tag"], order=boot["mode"],
                                       **reduce_phase(data["columns"], row)))
    require(len(output) == 48, "control coverage")
    return dict(v6_sha256=PIN, block_KiB=64, phases=output)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
