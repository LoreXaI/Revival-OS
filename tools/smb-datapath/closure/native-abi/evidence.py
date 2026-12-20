# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate native TX diagnostics at whole-message granularity."""
import csv
from collections import Counter
from pathlib import Path
import sys

FIELDS = ("route batch_B message_B status cbc ecb cbc_B ecb_B largest_B gather_B inplace_B "
          "first_cbc_B first_ecb_B last_cbc_B last_ecb_B setup accept send recv close "
          "wipe_B start_ns wall_ns thread_cpu_ns").split()


def check(ok, label):
    if not ok:
        raise ValueError(label)


def read_log(path, batch):
    records = []
    check(batch in (32768, 122880), "unsupported batch")
    with Path(path).open() as fo:
        for cols in csv.reader(fo):
            row = dict(zip(FIELDS,[cols[0], *map(int, cols[1:])], strict=True))
            check(row["batch_B"] == batch and row["start_ns"] > 0 and row["wall_ns"] > 0, "metadata")
            check(all(row[k] >= 0 for k in FIELDS[4:]), "counters")
            records.append(row)
    check(records, "no TX coverage")
    return records


def verify_lots(row, marvell):
    b, n = row["batch_B"], row["message_B"]
    check(131072 < n <= 8388688 and row["status"] == 0, "message")
    check(row["largest_B"] == b and row["gather_B"] == n and row["inplace_B"] == n and
          row["wipe_B"] == b + 32, "workspace")
    for mode, extra in (("cbc",64),("ecb",16)):
        expected = ((n+15)//16)*16 + extra
        check(row[mode+"_B"] == expected and row["first_"+mode+"_B"] == b and
              row[mode] == (expected+b-1)//b and row["last_"+mode+"_B"] == (expected-1)%b+1, mode)
    count = row["cbc"] + row["ecb"] if marvell else 0
    check(row["setup"] == (6 if marvell else 0) and row["close"] == count + (2 if marvell else 0)
          and row["accept"] == row["send"] == row["recv"] == count, "transport")


def verify_get(path, batch, lengths):
    """For one fresh isolated GET, with no concurrent clients."""
    rows = read_log(path, batch)
    matched = Counter()
    for r in rows:
        check(r["status"] == 0, "TX error")
        if r["route"] == "marvell":
            verify_lots(r, True)
            matched[r["message_B"]-80] += 1
        else:
            check(r["route"] in ("small", "control", "shape", "layout") and
                  r["message_B"] <= 131072 and not any(r[k] for k in FIELDS[4:21]), "unexpected route")
            if r["route"] == "small":
                matched[r["message_B"]-80] += 1
    check(matched == Counter(lengths), "READ coverage")
    return rows


def replay(folder, kib):
    b = 1024*kib
    for kind in ("ok","nomem","abort"):
        rows = read_log(folder/f"{kib}-{kind}.csv", b)
        if kind == "abort":
            row, = rows
            check(row["route"] == "discard" and row["status"] < 0 and row["ecb"] == 2 and
                  row["inplace_B"] == b-16 and row["wipe_B"] == b+32, "withdrawal")
            continue
        selected = "fixture" if kind == "ok" else "decline"
        expected = ["small"]*5 + [selected]*4 + ["layout","shape","shape","control"] + ["small"]*3 + [selected]
        check([r["route"] for r in rows] == expected, "routing")
        for i, row in enumerate(rows):
            check((row["status"] < 0) == (13 <= i < 16), "fallback error")
            if row["route"] == "fixture":
                verify_lots(row, False)
            else:
                check(not any(row[k] for k in FIELDS[4:21]), "declined activity")
    print(kib, "KiB Samba replay, allocation fallback and late withdrawal OK")


if __name__ == "__main__":
    for kib in (32,120):
        replay(Path(sys.argv[1]), kib)
