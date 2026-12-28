# SPDX-License-Identifier: GPL-3.0-or-later
"""Reopen only archived, completed windows. No probe, transport or calibration."""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from sim07b.retrans import PUBLIC, digest

from .bridge import check

FC = ("fc_sent", "good_fc_received", "bad_fc_received")


def extract(root):
    from eth06.t0_85.reduce85 import load, read

    close, origins, _ = load(root)
    out = []
    for w in close["windows"]:
        if w["status"] != "complete":
            continue
        alias, pins, _ = origins[w["id"]]
        row = {"index": w["index"], "direction": w["case"][:2]}
        for edge in ("before", "after"):
            name = w["id"] + "/" + edge + ".raw"
            text = read(root / alias / name, pins[name]).decode()
            values = {}
            for key in FC:
                (value,) = re.findall(
                    r"^\s*" + key + r":\s*(\d+)\s*$", text, re.MULTILINE
                )
                values[key] = int(value)
            row[edge] = dict(sha256=pins[name], **values)
        out.append(row)
    return out


def b2_examples():
    # Arithmetic witnesses only. Label slots within a frame from zero, skip
    # every tail and every control. One later group overtakes each hole.
    out = []
    for k in (1, 2, 7, 35):
        holes = []
        for i in range(k):
            length = 526 // k + int(i < 526 % k)
            later = 35 // k + int(i < 35 % k)
            start = 724 - length - later
            check(start >= 0, "frame")
            holes.append(
                {"read": 42 - i, "first_full": start, "n": length, "later": later}
            )
        missing = sum(r["n"] for r in holes)
        check(
            35545 + missing == 36071
            and 1448 * missing == 761648
            and sum(r["later"] for r in holes) == 35,
            "B2",
        )
        out.append(holes)
    return out


def report(fc):
    def source(name, pin):
        b = (PUBLIC / name).read_bytes()
        check(digest(b) == pin, name)
        return json.loads(b)

    r = source(
        "report.json",
        "55b1ad6117fbeed32bded54345f0577bb3195e1801c6ce45d6a1da239684e8ff",
    )
    w = source(
        "witness.json",
        "6bf1abcf742edf7cfb5aee10d9db899742187bfe4afc3c7a1f9e61e4d1de707b",
    )
    check(
        len(fc) == len({x["index"] for x in fc}) == 14
        and {x["index"] for x in fc if x["direction"] == "tx"}
        == {x["index"] for x in r["mac85"]},
        "coverage",
    )
    changes = [
        dict(index=x["index"], **{k: x["after"][k] - x["before"][k] for k in FC})
        for x in fc
    ]
    by = defaultdict(Counter)
    matches = defaultdict(Counter)
    windows = []
    for row in r["ram"]:
        name = row["group"]
        series = name.split("/")[0]
        flows = w["ram"]["groups"][name]
        socket = sum(f["pc_segments"] for f in flows)
        if name.endswith("-multi-bi"):
            socket += w["ram"]["reverse_in"]
        res = [x["nic_packets"] - socket for x in flows]
        R = min(res)
        S = row["deficit"]
        check(R == row["extra_packets"] and S == row["retx"], "R/S")
        high = int(R > 500)
        pos = int(S > 0)
        by[series].update(
            windows=1,
            high=high,
            positive=pos,
            repeats=S,
            high_adjusted=int(R - S > 500),
        )
        dose = sum(f["MiB"] for f in flows)
        rate = sum(f["rate"] for f in flows)
        if (dose, rate) == (32, 4):
            matches[str(len(flows)) + ("/high" if high else "/low")].update(
                windows=1, positive=pos
            )
        windows.append(
            {
                "group": name,
                "MiB": dose,
                "rate": rate,
                "sockets": len(flows),
                "R": R,
                "max_R": max(res),
                "S": S,
                "R_minus_S": R - S,
                "link_B": row["adjusted_link_B"],
            }
        )
    check(matches == r["matched"], "demand")
    return {
        "by": dict(by),
        "matched": dict(matches),
        "ram": windows,
        "mac85": r["mac85"],
        "flow_control": changes,
        "B2_accounting": b2_examples(),
        "frames": r["frames"],
        "read47": r["read47"],
    }


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1])), indent=2, sort_keys=True))
