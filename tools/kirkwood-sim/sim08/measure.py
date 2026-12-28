"""Private ARM926 observations -> portable, relative measurements (S5 ABI 1)."""

import csv
import itertools
import json
import struct
from bisect import bisect_left
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from .governor import harmonics, speed
from .guest import CASES, HERE

IDLE = ["idle", "none", "0", "0"]
GET = "aad1a238b705cba837f47119f42a40f58d4271ebc33fff0be04eed37bc908c62"
STOCK = "2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819"
JOBS = dict(
    native3="native",
    smooth3="smooth",  # Post-comparison cancellation and restart only.
    native4="native",
    tight3="tight",
    tight4="tight",
    curve="native",
    base2="stock",
    controls="native",
    sizes="native",
    others="smooth",
    **{p + str(n): p for p in ("native", "smooth", "short", "fine") for n in (1, 2)},
)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def check(ok):
    if not ok:
        raise ValueError("incomplete or inconsistent SIM-08 evidence")


def decode(raw, fine, cap):
    check(len(raw) >= 64)
    magic, abi, mask, port, size, count, lost, reason, start, deadline, end, _ = (
        struct.unpack("<8I4Q", raw[:64])
    )
    check((magic, abi, mask, port, lost, reason) == (0x31305950, 1, 16, 0, 0, 1))
    check(
        len(raw) == 64 * (count + 1) and 0 < count <= size and start < end <= deadline
    )
    last = start
    events = defaultdict(list)
    waits = defaultdict(list)
    opening = None
    limited = 0
    active = []
    for ns, pid, group, event, *a in struct.iter_unpack("<QIHH12I", raw[64:]):
        check(group == 5 and a[0] == 0 and last <= ns <= end and 1 <= event <= 11)
        last = ns
        events[event].append((ns, a))
        if event == 6:
            (
                _,
                tick,
                current,
                minimum,
                maximum,
                mark,
                ref,
                hi,
                issued,
                high,
                done,
                upper,
            ) = a
            check(not (hi or high or upper))
            check(
                current == speed(done, ref, (tick - mark) & 0xFFFFFFFF, 100, fine=fine)
            )
            check(maximum == (cap * 1024 if current > minimum else 0))
            limited += bool(maximum and current > maximum)
            active.append(issued - done)
        elif event == 7:
            check(a[2] in range(1, 6) and not opening)
            opening = ns, a[2]
        elif event == 8:
            check(opening and a[2] == opening[1])
            waits[a[2]].append((opening[0], ns))
            opening = None
    check(not opening and len(events[1]) == len(events[11]) == 1)
    t0, first = events[1][0]
    t1, final = events[11][0]
    sectors = 1048448
    check(first[2:6] == [100, 1, 256, 4] and first[7:11] == [0, 0, sectors, 0])
    check(final[2:5] == [0, sectors, 0] and t1 == last)
    check(len(events[2]) == len(events[3]) == len(events[4]) == 8191)
    check(
        all(a[3:8] == [128 * i, 0, 128, 0, 0] for i, (_, a) in enumerate(events[3], 1))
    )
    check(all(a[3:5] == [128, 1] for _, a in events[4]))
    check(limited == len(waits[1]) and len(waits[4]) == 1)
    done = [ns for ns, _ in events[4]]
    spectrum = harmonics([(0, (ns - t0) // 1000, 64) for ns in done])
    wait = {
        str(k): [len(v), sum(b - a for a, b in v), max(b - a for a, b in v)]
        for k, v in waits.items()
        if v
    }
    data = {
        "records": count,
        "decisions": [a for _, a in events[6] if a[4] and a[2] > a[4]][:2],
        "mark_events": [a for _, a in events[5]],
        "marks": len(events[5]),
        "checks": len(active),
        "minimum_KiB_s": sorted({a[3] for _, a in events[6]}),
        "depth_tests": len(events[9]),
        "busy_tests": len(events[10]),
        "signed_pending_sectors": [min(active), max(active)],
        "wait": wait,
        "duration_ns": t1 - t0,
        "completed_64K": len(done),
        "harmonics": spectrum,
        "peak_blocks_100ms": max(
            i + 1 - bisect_left(done, t - 99999999) for i, t in enumerate(done)
        ),
        "sleeps_ns": [[a - t0, b - t0] for a, b in waits[1]],
        "checkpoint_ns": [[a - t0, b - t0] for a, b in waits[3]],
    }
    return data, t0, done


def association(edges, times, lo, hi):
    """Min/max counts over a single shared clock offset, right-open intervals."""
    net = Counter()
    for a, b in edges:
        # a <= time + offset < b. Each crossing changes the total at that offset.
        for point, sign in ((a, 1), (b, -1)):
            for event in times[
                bisect_left(times, point - hi) : bisect_left(times, point - lo)
            ]:
                net[point - event] += sign
    total = sum(
        bisect_left(times, b - lo) - bisect_left(times, a - lo) for a, b in edges
    )
    high = low = total
    for stamp in sorted(net):
        total += net[stamp]
        low, high = min(low, total), max(high, total)
    return [len(edges), sum(b - a for a, b in edges), low, high]


def network(path):
    rows = path.read_text().splitlines()
    out = {}
    for family, keys in [
        ("Tcp:", ["RetransSegs", "OutSegs"]),
        ("TcpExt:", ["TCPLossProbes", "TCPTimeouts"]),
    ]:
        labels, values = [r.split()[1:] for r in rows if r.startswith(family)]
        check(len(labels) == len(values))
        out.update((key, int(values[labels.index(key)])) for key in keys)
    return out


def series(folder, profile):
    stream = [json.loads(l) for l in (folder / "b03.jsonl").read_text().splitlines()]

    def select(event):
        return [v for v in stream if v["event"] == event]

    plan = json.loads((folder / "plan.json").read_text())
    check(stream[-1]["event"] == "close" and select("release")[0]["restored"])
    images = {
        name[:-4]: h
        for h, name in (
            r.split() for r in (HERE / "images.sha256").read_text().splitlines()
        )
    }
    image = dict(images, stock=STOCK)[profile]
    check(
        select("boot08")[0]["image"] == image and select("images")[0]["kernel"] == STOCK
    )
    check(plan["image"] == ("stock" if profile == "stock" else image))
    check(plan["cases"] == list(map(list, CASES[plan["case"]])))
    check(len(select("get")) == len(plan["cases"]))
    if plan["case"] in ("early", "late"):
        check(len(select("cancel")) == 2)
        for r in select("cancel"):
            check(
                r["running"]["status"][0] == "check" and r["stopped"]["status"] == IDLE
            )
    results = []
    for i, (kib, cap, lead, s5) in enumerate(plan["cases"]):
        path = folder / ("b03-" + str(i))
        get = select("get")[i]
        check(get["trace"] == digest(path / "trace.csv") and get["digest"] == GET)
        check(
            get["tree"] == digest(path / "read-tree.csv")
            and get["setting"] == kib * 1024
        )
        trees = list(csv.DictReader((path / "read-tree.csv").read_text().splitlines()))
        check(len({x["tree_id"] for x in trees}) == 1)
        rows = list(csv.DictReader((path / "trace.csv").read_text().splitlines()))
        n = (49 * 1024 + kib - 1) // kib
        check(
            len(trees) == n
            and [x["event"] for x in rows]
            == ["begin"] + ["eligible", "submit", "recv", "sink"] * n + ["end"]
        )
        check(
            all(
                int(a["end_ns"]) <= int(b["start_ns"])
                for a, b in itertools.pairwise(rows)
            )
        )
        check(
            all(
                int(a["status"]) == 0 and int(a["start_ns"]) <= int(a["end_ns"])
                for a in rows
            )
        )
        begin = int(rows[0]["start_ns"])
        times = []
        for j, tree in enumerate(trees):
            _, sub, recv, sink = rows[1 + j * 4 : 5 + j * 4]
            length = min(kib, 49 * 1024 - j * kib) * 1024
            check(
                all(
                    int(x["offset"]) == j * kib * 1024 and int(x["length"]) == length
                    for x in (sub, recv, sink, tree)
                )
            )
            check(int(sub["seq"]) == int(recv["seq"]) == int(tree["seq"]) == j + 1)
            check(int(sub["cipher_id"]) == 1 and int(sub["max_read"]) == kib * 1024)
            check(int(recv["result"]) == int(sink["result"]) == length)
            times.append([int(r["end_ns"]) - begin for r in (sub, recv, sink)])
        pre = select("before")[i]["pre"]
        before, after = (select(e)[i]["md"] for e in ("before", "after"))
        finish = int(rows[-1]["end_ns"])
        check(
            before["end_ns"] <= begin < finish <= after["start_ns"]
            and pre["status"] == IDLE
        )
        stop = after
        if cap:
            check(
                all(
                    x["speed_max"] == str(cap * 1024) + " (local)"
                    and x["status"][0] == "check"
                    and x["status"][2:] == ["0", "0"]
                    for x in (before, after)
                )
            )
            (stop,) = [r["md"] for r in select("restored") if r["idx"] == i]
            check(stop["status"] == IDLE and stop["speed_max"] == pre["speed_max"])
        else:
            check(before["status"] == after["status"] == IDLE)

        def delta(a, b):
            return [y - x for x, y in zip(a["cpu_ticks"], b["cpu_ticks"])]

        net = network(path / "net-in")
        diff = {k: v - net[k] for k, v in network(path / "net-out").items()}
        row = {
            "kib": kib,
            "cap": cap,
            "lead_ms": lead,
            "profile": profile,
            "reads_ns": times,
            "net": diff,
            "duration_ns": finish - begin,
            "ticks_get": delta(before, after),
            "ticks_total": delta(pre, stop),
            "total_bracket_ns": stop["end_ns"] - pre["start_ns"],
            "member_sectors_get": [
                after[k][2] - before[k][2] for k in ("sdb_stat", "sdc_stat")
            ],
            "member_sectors_total": [
                stop[k][2] - pre[k][2] for k in ("sdb_stat", "sdc_stat")
            ],
        }
        if s5:
            md, start, done = decode(
                (path / "s5.bin").read_bytes(),
                profile in ("fine", "smooth", "tight"),
                cap,
            )
            # /proc/uptime truncates to centiseconds. Constant offset, no suspend.
            bounds = [
                (
                    x["start_ns"] - round(x["uptime_s"] * 1e9) - 10**7,
                    x["end_ns"] - round(x["uptime_s"] * 1e9),
                )
                for x in (pre, before, after, stop)
            ]
            lo, hi = max(x for x, _ in bounds), min(y for _, y in bounds)
            check(lo <= hi)
            md["origin_ns"] = [start + lo - begin, start + hi - begin]
            md["blocks_per_read"] = []
            for a, b, _ in times:
                # Intersection and union across admissible clock offsets.
                def amount(left, right, a=a, b=b, done=done, begin=begin):
                    return max(
                        0,
                        bisect_left(done, begin + b - right)
                        - bisect_left(done, begin + a - left),
                    )

                mid = (lo + hi) // 2
                md["blocks_per_read"].append(
                    [amount(lo, hi), amount(mid, mid), amount(hi, lo)]
                )
            sinks = [begin] + [begin + r[2] for r in times]
            pairs = list(itertools.pairwise(sinks))
            md["exposure"] = [
                association(
                    [(a, b) for a, b in pairs if (b - a > 150000000) == flag],
                    done,
                    lo,
                    hi,
                )
                for flag in (True, False)
            ]
            x, y = max(pairs, key=lambda ab: ab[1] - ab[0])
            md["max_possible_checkpoint"] = any(
                a + start + lo < y and b + start + hi > x
                for a, b in md["checkpoint_ns"]
            )
            row["md"] = md
        results.append(row)
    return {
        "adapter": plan["adapter"],
        "driver": plan["code"],
        "image": image,
        "cancellations": len(select("cancel")),
        "raw": {
            p.relative_to(folder).as_posix(): digest(p)
            for p in sorted(folder.rglob("*"))
            if p.is_file()
        },
        "rows": results,
    }


def extract(root):
    return {name: series(Path(root) / name, p) for name, p in JOBS.items()}
