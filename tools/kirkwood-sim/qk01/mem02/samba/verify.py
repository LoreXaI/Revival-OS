# SPDX-License-Identifier: GPL-3.0-or-later
"""Check MEM-02 synthetic layout rows. Optionally reconcile H3 provider diagnostics."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

MIB = 1 << 20
LOT = 120 * 1024
GET = [8 * MIB] * 6 + [MIB]
PROOF = "1731cbac4edbfa8246b6772d3400288e01429a6675cabb804b5670fbd4cac375"
TRACE = "220fd7ea6764f82d9ea01f6587912bf8fe7733e7875c4d8df0dc657c630215d1"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def layout(rows):
    sizes = {130993, 131072, 245615, 245616, 245617, 245631, 245632, MIB, 8*MIB-1, 8*MIB}
    pending = {(d, o) for d in sizes for o in (0, 1, 16, 4095)}
    table = {}
    for row in rows:
        d, offset = int(row["data_B"]), int(row["payload_page_offset"])
        check((d, offset) in pending, "unknown or duplicate case")
        pending.remove((d, offset))
        msg = d + 80
        pad = -msg % 16
        total = 64 + msg + pad
        whole, tail = divmod(64 + msg, LOT)
        direct = (whole - 1) * LOT + (0 if pad else tail)
        expected = dict(data_B=d, payload_page_offset=offset, message_B=msg, pad_B=pad,
                        sink_B=total, lots=(total + LOT - 1) // LOT, mono_gather_B=msg-direct,
                        mono_saved_B=direct, mono_full_saved=whole-1, max_slices=4)
        check({k: int(v) for k, v in row.items()} == expected, "geometry")
        if offset == 0:
            table[d] = expected
    check(not pending, "incomplete grid")
    return table


def read_pin(path, pin):
    raw = path.read_bytes()
    check(sha256(raw).hexdigest() == pin, "unexpected physical input")
    return raw


def diagnostic(folder, table):
    report = json.loads(read_pin(folder / "result.json", PROOF))
    check(report["status"] == "verified" and report["diagnostic"] is True and
          report["cost_evidence"] is report["fit_allowed"] is False and
          report["cleanup_verified"] and report["postflight_verified"], "diagnostic scope")
    sw, hw = report["results"]
    check(sw["arm"] == "S0" and hw["arm"] == "S1" and sw["sha256"] == hw["sha256"]
          and sw["verified_bytes"] == hw["verified_bytes"] == sum(GET)
          and hw["tx_sha256"] == TRACE and hw["provider_actual"] == "marvell"
          and hw["provider_matches_expected"] and hw["fallback_ops"] == 0, "S1 proof")
    raw = read_pin(folder / "S1" / "s1.csv", TRACE)
    traces = list(csv.reader(raw.decode().splitlines()))
    data = [row for row in traces if row[0] != "control"]
    check(len(traces) - len(data) == hw["s1_control_rows"], "controls")
    for d, event, row in zip(GET, hw["data"], data, strict=True):
        layout_row = table[d]
        n, m = layout_row["lots"], layout_row["message_B"]
        check(event["file_B"] == d and event["provider"] == row[0] == "marvell"
              and list(map(int, row[1:])) == [m, 0, n, n, layout_row["sink_B"], m + 16,
                                               LOT, m, m, LOT+32], "physical counters")
    return dict(result_sha256=PROOF, trace_sha256=TRACE, data_messages=len(data),
                gathered_B=sum(table[d]["message_B"] for d in GET))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--proof", type=Path, help="directory of sealed H3 49 MiB diagnostic")
    args = parser.parse_args()
    with args.rows.open(newline="") as stream:
        table = layout(csv.DictReader(stream))
    report = dict(schema="mem02-s1-layout-v1", source_kind="synthetic", fit_allowed=False,
                  cases=40, mono_full_saved=sum(table[d]["mono_full_saved"] for d in GET),
                  mono_saved_B=sum(table[d]["mono_saved_B"] for d in GET),
                  mono_gather_B=sum(table[d]["mono_gather_B"] for d in GET),
                  physical_diagnostic=diagnostic(args.proof, table) if args.proof else None)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
