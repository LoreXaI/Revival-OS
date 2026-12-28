# SPDX-License-Identifier: GPL-3.0-or-later
"""G7. Sender kernel events in a separate disposable ARM926 build."""

import itertools
import json
from unittest.mock import patch

from . import mss
from .delivery import HERE, check, digest

KERNEL = "fd597df2996d7ed1b8886d647bbe3d17f5a7aafb0d2ebe825ecf815e800b25a8"
ORIGINAL = "2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819"


def instrument():
    original = mss.instrument()
    marker = '    printf("RESULT '
    check(original.count(marker) == 1, "endpoint")
    return original.replace(
        marker,
        """    if (tx) {
        char line[256];
        FILE *g=fopen("/proc/g7","r");
        CHECK(g);
        while (fgets(line,sizeof line,g)) fputs(line,stdout);
        CHECK(feof(g) && !fclose(g));
    }
"""
        + marker,
    )


def acquire(lab, work, kernel):
    from . import guest

    check(digest(kernel) == KERNEL, "kernel")
    with patch.object(mss, "instrument", return_value=instrument()):
        mss.build(lab, work)
    path = work / "sources.json"
    src = json.loads(path.read_bytes())
    check(src["kernel"] == ORIGINAL, "base")
    src.update(
        diagnostic=KERNEL,
        kernel_patch=digest(HERE / "arm926.patch"),
        timer_plan=digest(HERE / "TIMERS.md"),
    )
    path.write_text(json.dumps(src, sort_keys=True, indent=2) + "\n")
    original = guest.run.command

    def command(p, *args):
        return original(dict(p, kernel=kernel), *args)

    with patch.object(guest.run, "command", command):
        mss.acquire(lab, work)


FIELDS = [
    "tag",
    "ns",
    "tick",
    "due",
    "una",
    "nxt",
    "write",
    "wnd",
    "cwnd",
    "out",
    "srtt8",
    "mss",
    "detail",
]


def parse(lines):
    series = []
    for line in lines:
        if line.startswith("G7H "):
            _, idx, count = line.split()
            check(int(idx) == len(series) and 0 < int(count) <= 2048, "trace size")
            series.append({"count": int(count), "events": []})
        elif line.startswith("G7 "):
            _, tag, *fields = line.split()
            check(
                tag in "WAKFRNDULP" and len(fields) == len(FIELDS) - 1, "trace format"
            )
            series[-1]["events"].append([tag, *map(int, fields)])
    return series


def extract(work):
    with patch.object(mss, "instrument", return_value=instrument()):
        packets = mss.extract(work)
    trace = work / "guest.log"
    logs = parse(trace.read_text().splitlines())
    records = []
    from collections import Counter

    for series, c in zip(logs, packets["cases"], strict=True):
        events = series["events"]
        check(len(events) == series["count"] and events[0][0] == "W", "incomplete")
        counts = Counter(r[0] for r in events)
        check(
            counts["W"] == 12
            and counts["R"] == len(c["copies"])
            and counts["R"] + counts["N"] == c["probes"],
            "endpoint",
        )
        # A firing is anchored to the last observed arm and traced until its
        # classification. Keep intervening writes and all ACKs in these spans.
        selected = set()
        for i, e in enumerate(events):
            if e[0] == "F":
                arm = max(j for j in range(i) if events[j][0] == "A")
                stop = next(
                    (j for j in range(i + 1, len(events)) if events[j][0] in "DULPF"),
                    len(events) - 1,
                )
                selected.update(range(arm, stop + 1))
        if c["scenario"].endswith("hold"):
            edge = 4 * 65536
            i = max(j for j, r in enumerate(events) if r[0] == "A" and r[5] == edge)
            ack = next(
                j
                for j in range(i + 1, len(events))
                if events[j][0] == "K" and events[j][4] >= edge
            )
            selected.update(range(i, ack + 1))
        # Bridge observation kept independent of kernel time.
        copies = mss.assess(c)["copies"]
        records.append(
            {
                "name": c["scenario"],
                "source": c["source"],
                "counts": dict(counts),
                "events": [[i, *events[i]] for i in sorted(selected)],
                "copies": copies,
                "spans": c["copies"],
                "probes": c["probes"],
                "ooo": c["ooo"],
                "dsack": c["dsack"],
                "rto": c["rto"],
                "rx_errors": c["rx_errors"],
                "pending": len(c["pending"]),
            }
        )
    return {
        "origin": packets["origin"],
        "trace": digest(trace),
        "sources": packets["sources"],
        "fields": ["index", *FIELDS],
        "cases": records,
    }


def audit(c):
    from collections import Counter

    ev = [dict(zip(["index", *FIELDS], r, strict=True)) for r in c["events"]]
    counts = Counter(x["tag"] for x in ev)
    check(
        all(counts[k] == c["counts"].get(k, 0) for k in "FRNDULP"),
        "missing classification",
    )
    check(not any(c["rto"]) and not any(map(any, c["rx_errors"])), "endpoint exclusion")
    episodes = []
    repeats = iter(zip(c["copies"], c["spans"], strict=True))
    for i, f in enumerate(ev):
        if f["tag"] != "F":
            continue
        a = max((r for r in ev[:i] if r["tag"] == "A"), key=lambda r: r["index"])
        end = next(j for j in range(i + 1, len(ev)) if ev[j]["tag"] in "DULPF")
        span = ev[ev.index(a) : end + 1]
        check(
            all(
                y["index"] == x["index"] + 1 and y["ns"] >= x["ns"]
                for x, y in itertools.pairwise(span)
            ),
            "gap",
        )
        check(
            f["detail"] == 5
            and a["due"] == f["due"] <= f["tick"]
            and a["nxt"] == f["nxt"],
            "expiry",
        )
        action = ev[i + 1]
        check(action["tag"] in "RN", "no action")
        data = f["write"] - f["nxt"]
        credit = f["una"] + f["wnd"] - f["nxt"]
        ep = {
            "out": f["out"],
            "cwnd": f["cwnd"],
            "next_B": f["nxt"],
            "queued_B": data,
            "credit_B": credit,
            "mss": f["mss"],
            "arm_ticks": a["due"] - a["tick"],
            "elapsed_ns": f["ns"] - a["ns"],
            "branch": action["tag"],
            "verdict": ev[end]["tag"],
            "ack_dsack": [r["detail"] for r in ev[i + 2 : end] if r["tag"] == "K"],
        }
        if action["tag"] == "R":
            check(ep["verdict"] == "D" and ep["ack_dsack"][-1] == 1, "DSACK verdict")
            copy, segment = next(repeats)
            check(
                f["nxt"] == action["nxt"] == segment[1] == copy["end_B"]
                and action["detail"] == segment[1] - segment[0] == copy["length_B"],
                "join",
            )
            ep.update(
                length_B=action["detail"],
                dsack_after=copy["dsack_after"],
                external_credit=copy["right_edge"],
            )
        else:
            ep["new_B"] = action["nxt"] - f["nxt"]
            check(
                ep["new_B"] == f["mss"] > 0
                and ep["verdict"] == "U"
                and f["out"] == f["cwnd"],
                "new probe",
            )
        episodes.append(ep)
    check(next(repeats, None) is None and len(episodes) == c["probes"], "balance")
    result = {"name": c["name"], "source": c["source"], "episodes": episodes}
    if c["name"].endswith("hold"):
        arm = [r for r in ev if r["tag"] == "A" and r["nxt"] == 262144][-1]
        result["hold"] = {
            "kernel": arm["out"],
            "bridge": c["pending"],
            "ticks": arm["due"] - arm["tick"],
            "copies": len(c["copies"]),
        }
    return result


def report(data):
    check(data["fields"] == ["index", *FIELDS], "schema")
    for p, c in zip(mss.plan(), data["cases"], strict=True):
        check((p["scenario"], p["source"]) == (c["name"], c["source"]), "order")
    rows = [audit(c) for c in data["cases"]]
    return {
        "rows": rows,
        "events": sum(sum(c["counts"].values()) for c in data["cases"]),
        "firings": sum(len(r["episodes"]) for r in rows),
        "total_copies": sum(len(c["copies"]) for c in data["cases"]),
    }
