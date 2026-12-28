"""Private S5 plus barrier events on disposable 512 MiB disks. All intervals in ns."""

from bisect import bisect_left
from collections import Counter, defaultdict
from functools import partial
from itertools import pairwise, product
from pathlib import Path
from statistics import median
from struct import iter_unpack, unpack
from types import FunctionType

from .. import measure
from ..governor import harmonics, speed
from ..measure import check
from .barrier import bucket as index_of
from .carry import Carry
from .deadline import Deadline
from .pacing import MASK, TICK, Gate
from .sectors import Sectors

HERE = Path(__file__).parent
ZONES = tuple(product(("ram", "mixed"), ("early", "late"), ("smooth", "gate"))) + (
    ("mixed", "early", "deadline"),
    ("mixed", "late", "deadline"),
    *product(("third/mixed",), ("early", "late"), ("original", "smooth", "carry")),
    *product(("sector-pairs/mixed",), ("early", "late"), ("gate", "sectors")),
)


def stats(v):
    if not v:
        return [0, 0, 0, 0, 0]
    v = sorted(v)
    return [len(v), sum(v), median(v), v[(95 * len(v) - 1) // 100], v[-1]]


def decode(
    raw, fine, cap, incremental=False, sectors=False, original=False, carry=False
):
    check(len(raw) >= 64 and cap == 32)
    magic, abi, mask, port, size, n, lost, reason, start, expiry, end, _ = unpack(
        "<8I4Q", raw[:64]
    )
    check((magic, abi, mask, port, lost, reason) == (0x31305950, 1, 16, 0, 0, 1))
    check(64 * (n + 1) == len(raw) and 0 < n <= size and start < end <= expiry)
    gate = Gate()
    direct = fine or original
    fraction = Carry()
    accumulator = Sectors()
    deadline = Deadline(8, 10, 32)
    arrivals = []
    bucket_zero = []
    clock = start
    events = Counter()
    waits = defaultdict(list)
    opened = {}
    occupancy = Counter()
    intervals = []
    writes = []
    pending = []
    done = []
    blocked = []
    holds = []
    examples = []
    q = 10 if fine else (50 if original else 0)
    issued = 0
    need_wait = False
    sleeping = None
    start_md = finish = None
    credits = 0
    prediction = None
    for ns, pid, g, e, *a in iter_unpack("<QIHH12I", raw[64:]):
        check(g == 5 and a[0] == 0 and 1 <= e <= 15 and clock <= ns <= end)
        events[e] += 1
        clock = ns
        if prediction is not None:
            check(e == 12)
        if need_wait:
            check(e == 7 and a[2] == (1 if direct else 6))
        if e == 1:
            check(a[2:6] == [100, 1, 256, 4] and a[7:11] == [0, 0, 1048448, 0])
            start_md = ns
        elif e == 3:
            issued += 128
            check(a[3:8] == [issued, 0, 128, 0, 0])
        elif e == 4:
            check(a[3:5] == [128, 1])
            done.append(ns)
        elif e == 6:
            (
                _,
                tick,
                current,
                minimum,
                maximum,
                mark,
                ref,
                hi,
                sent,
                high,
                completed,
                upper,
            ) = a
            check(sent == issued and not (hi or high or upper))
            check(
                current == speed(completed, ref, (tick - mark) & MASK, 100, fine=fine)
            )
            check(minimum == 1000 and maximum == (32768 if current > minimum else 0))
            if direct:
                need_wait = current > 32768
            else:
                if carry:
                    q = fraction.update(tick * TICK, issued // 2, 32768)
                    state = fraction.credit
                elif incremental:
                    q = deadline.update(tick * TICK, issued // 2, 32768)
                    state = deadline.due & MASK
                else:
                    q = gate.step(tick, issued // 2, 32768, 8)
                    state = gate.credit
                    if sectors:
                        check(accumulator.update(tick * TICK, issued // 2, 32768) == q)
                        state *= 2
                        check(state == 100 * accumulator.whole + accumulator.remainder)
                prediction = [tick, 32768, state, q, issued]
        elif e == 12:
            check(not direct and prediction == a[1:6])
            prediction = None
            need_wait = q > 0
            if q:
                credits += 1
                if len(examples) < 2:
                    examples.append(a[1:6])
        elif e == 7:
            check(sleeping is None and a[2] in (1, 2, 3, 4, 6))
            check(need_wait == (a[2] in (1, 6)))
            sleeping = (ns, a[2], a[1])
            if need_wait:
                if blocked:
                    blocked[-1].append(issued)
                blocked.append([issued])
                check(len(opened) == a[3] // 128 and a[3] % 128 == 0)
                pending.append([len(opened), len(done), q])
            need_wait = False
        elif e == 8:
            check(sleeping and a[2] == sleeping[1])
            waits[a[2]].append([sleeping[0], ns])
            if a[2] in (1, 6):
                check(len(opened) * 128 == a[3])
                pending[-1].extend(
                    [
                        len(opened),
                        len(done) - pending[-1][1],
                        (a[1] - sleeping[2]) & MASK,
                    ]
                )
            sleeping = None
        elif e == 11:
            check(a[2:5] == [0, 1048448, 0] and not opened)
            finish = ns
        elif e == 13:
            idx, sector, count = a[1:4]
            check(
                idx == index_of(sector)
                and sector not in opened
                and sector == 128 * (events[e] - 1)
            )
            opened[sector] = (ns, idx)
            if occupancy[idx] == 0:
                intervals.append([ns, idx])
            occupancy[idx] += 1
            check(occupancy[idx] == count)
        elif e == 14:
            idx, sector, count = a[1:4]
            first, bucket = opened.pop(sector)
            check(bucket == idx and occupancy[idx] == count)
            occupancy[idx] -= 1
            holds.append(ns - first)
            if not occupancy[idx]:
                for v in reversed(intervals):
                    if v[1] == idx and len(v) == 2:
                        v.append(ns)
                        break
        elif e == 15:
            idx, raised, ok, lo, hi = a[1:6]
            check(ok == 1)
            arrivals.append(ns)
            if idx == 0:
                bucket_zero.append([ns, pid, raised, lo + (hi << 32)])
            writes.append([idx, raised, lo + (hi << 32)])
    check(not (sleeping or opened or prediction or need_wait))
    check(events[1] == events[11] == 1)
    check(events[12] == (0 if direct else events[6]))
    check(all(events[i] == 8191 for i in (2, 3, 4, 13, 14)))
    check(start_md < finish and blocked and all(len(v) == 3 for v in intervals))
    blocked[-1].append(issued)
    check(all(y >= x for x, y in blocked))
    wait = waits[1 if direct else 6]
    check(len(blocked) == len(wait) == len(pending))
    check(direct or credits == len(wait))
    check(all(len(x) == 6 for x in pending))
    data = {
        "checkpoint_ns": [[a - start_md, b - start_md] for a, b in waits[3]],
        "events": dict(events),
        "zero": bucket_zero,
        "start_ns": start_md,
        "entry_times_ns": arrivals,
        "duration_ns": finish - start_md,
        "wait_ns": {
            str(k): stats([y - x for x, y in vals]) for k, vals in waits.items()
        },
        "held_ns": stats(holds),
        "occupied_ns": stats([z - x for x, _, z in intervals]),
        "gated_write_ns": stats([v for _, k, v in writes if k]),
        "free_write_ns": stats([v for _, k, v in writes if not k]),
        "write_buckets": dict(Counter(i for i, _, _ in writes)),
        "peak_blocks": max(
            i + 1 - bisect_left(done, t - 99999999) for i, t in enumerate(done)
        ),
        "first_issue_blocks": blocked[0][0] // 128,
        "first_waits": examples,
        "f1": harmonics([(0, (n - start_md) // 1000, 64) for n in done])[1],
        "returns": [
            [x - start_md, y - x, (b - a) // 128, p[0], p[3], p[4], p[2], p[5]]
            for (x, y), (a, b), p in zip(wait, blocked, pending, strict=True)
        ],
    }
    return data, start_md, done


def extract(path):
    # Reuse B05's integrity, clock, CPU and sector checks without changing v1 globals.

    result = {}
    for mode, phase, kernel in ZONES:
        name = f"{mode}-{phase}-{kernel}"
        folder = path / name

        decoder = partial(
            decode,
            original=kernel == "original",
            carry=kernel == "carry",
            incremental=(kernel == "deadline"),
            sectors=kernel == "sectors",
        )
        common = FunctionType(
            measure.series.__code__, dict(vars(measure), decode=decoder, HERE=HERE)
        )
        rec = common(folder, kernel)
        check(len(rec["rows"]) == 1 and rec["cancellations"] == 2)
        row = rec["rows"][0]
        check(row["lead_ms"] == (5250 if phase == "early" else 5750))
        md = row["md"]
        start = md.pop("start_ns")
        arrivals = md.pop("entry_times_ns")
        lo, hi = md["origin_ns"]
        md["possible_write_exits_get"] = sum(
            lo + t - start < row["duration_ns"] and hi + t - start >= 0
            for t in arrivals
        )
        bucket_zero = md.pop("zero")
        md["possible_zero_exits_get"] = sum(
            lo + t - start < row["duration_ns"] and hi + t - start >= 0
            for t, *_ in bucket_zero
        )
        if mode.endswith("mixed"):
            lines = (folder / "b03-0/writes").read_text().splitlines()
            check("COMPLETE" in lines)
            times = [
                round(float(t.split()[0]) * 100)
                for t in lines
                if t[:1].isdigit() and "." in t.split()[0]
            ]
            check(len(times) == 129 and times == sorted(times))
            check(len(bucket_zero) == 128)
            row["zero_distinct_tasks"] = len({v[1] for v in bucket_zero})
            cycles = list(zip(bucket_zero, pairwise(times), strict=True))
            row["zero_matches"] = [
                sum(
                    (x + margin) * 10**7 <= t - d and t <= (y + 1 - margin) * 10**7
                    for (t, _, _, d), (x, y) in cycles
                )
                for margin in (0, 1)
            ]
            row["zero_crossing_ns"] = [
                stats([v for _, _, k, v in bucket_zero if bool(k) == flag])
                for flag in (False, True)
            ]
            first, last = [t * 10**7 - start for t in (times[0], times[-1])]
            row["writer_from_md_ns"] = [first, last]
            row["writer_latest_vs_get_ns"] = last + 10**7 + hi
            row["write_cycle_cs"] = [y - x for x, y in pairwise(times)]
        result[name] = rec
    return result


def report(inputs):
    rows = {}
    for name, run in inputs.items():
        (row,) = run["rows"]
        md = row["md"]
        ends = [0] + [v[2] for v in row["reads_ns"]]
        cpu = row["ticks_total"]
        ret = md["returns"]
        check(sum(v[2] for v in ret) + md["first_issue_blocks"] == 8191)
        check(all(b == c + d for _, _, _, b, c, d, _, _ in ret))
        check(md["events"].get("11", md["events"].get(11)) == 1)
        rows[name] = {
            "waits": len(ret),
            "empty": sum(v[2] == 0 for v in ret),
            "issued_blocks": stats([v[2] for v in ret]),
            "pending_in": stats([v[3] for v in ret]),
            "pending_out": stats([v[4] for v in ret]),
            "requested_ticks": dict(Counter(v[6] for v in ret)),
            "actual_ticks": stats([v[7] for v in ret]),
            "md": round(8191 / 16 * 1e9 / md["duration_ns"], 5),
            "peak_MiB": md["peak_blocks"] / 16,
            "get": round(49e9 / row["duration_ns"], 5),
            "gap_ms": max(b - a for a, b in pairwise(ends)) / 1e6,
            "cpu_ticks": sum(cpu[:3] + cpu[5:]),
            "write_cycle_cs": stats(row.get("write_cycle_cs", [])),
            "barrier_ns": md["held_ns"],
            "occupied_ns": md["occupied_ns"],
            "blocked_ns": md["gated_write_ns"],
            "free_ns": md["free_write_ns"],
        }
    comparisons = {}
    for mode, phase, policy in ZONES:
        if (
            policy == "original"
            or (policy == "smooth" and not mode.startswith("third"))
            or (mode.startswith("sector-pairs") and policy == "gate")
        ):
            continue
        name = mode + "-" + phase
        reference = (
            "gate"
            if policy == "sectors"
            else ("original" if policy == "smooth" else "smooth")
        )
        ref, test = (rows[name + "-" + k] for k in (reference, policy))
        comparisons[name + "-" + policy] = {
            "reference": reference,
            "saves_cpu_without_regression": test["cpu_ticks"] < ref["cpu_ticks"]
            and test["get"] >= ref["get"]
            and test["write_cycle_cs"][1] <= ref["write_cycle_cs"][1]
            and abs(test["md"] - 32) <= 1.6,
            "passes_md_get": test["waits"] < 200
            and test["empty"] <= 0.05 * test["waits"]
            and abs(test["md"] - 32) <= 1.6
            and test["get"] >= 0.95 * ref["get"]
            and test["gap_ms"] <= 1.05 * ref["gap_ms"],
            "delta_pct": {
                k: round((test[k] / ref[k] - 1) * 100, 3)
                for k in ("get", "md", "gap_ms", "cpu_ticks", "peak_MiB", "waits")
            },
        }
    return {"rows": rows, "comparisons": comparisons}
