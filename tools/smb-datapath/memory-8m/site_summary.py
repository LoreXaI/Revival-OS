"""Reproduce B1 site statistics from one closed, exported SIM-06 batch."""
import argparse
from collections import Counter
import json
from statistics import median

import contrast
import sites


def groups(records):
    """Distinguish residency and recurring virtual positions. No address fields."""
    check = sites.check
    sums = sites.summarize(records)
    check(all(r["site_count"] == 14 and r["sequence"] == i for i, r in enumerate(records, 1)),
          "site count or sequence")
    check(sums["unattributed_minflt"] + sum(sums["faults_by_site"].values()) == sums["thread_minflt"],
          "fault reconciliation")
    full = [r for r in records if r["message_bytes"] == 122960]
    check(full, "no full response")
    hist = Counter()
    for r in full:
        count = r["page_counts"]
        res = r["resident_pages"]
        check(31 <= count["initial"] <= 32 and 31 <= count["grown"] <= 32 and 30 <= count["source"] <= 31,
              "4 KiB page coverage")
        if None in res.values():
            hist["missing"] += 1
            continue
        check(all(0 <= res[k] <= count[k if k in ("source", "grown") else "initial"] for k in sites.SAMPLES),
              "resident pages above range")
        d = r["minor_by_site"]["data"]
        added = res["after_payload"] - res["after_body"]
        hist["observed"] += 1
        hist["source_resident"] += res["source"] == count["source"]
        hist["initial_resident"] += res["allocated"] == count["initial"]
        hist["after_payload_resident"] += res["after_payload"] == count["initial"]
        hist["gather_positive"] += d > 0
        hist["resident_delta_equals_faults"] += added == d
        hist["positive_equal"] += added == d and d > 0
        hist["populated_during_payload"] += added
        hist["faults_during_payload"] += d
    return dict(**sums, full_calls=len(full), full_page_stats=dict(hist),
                full_initial_pages=dict(Counter(r["page_counts"]["initial"] for r in full)),
                full_payload_faults=dict(Counter(r["minor_by_site"]["data"] for r in full)),
                full_grow_faults=dict(Counter(r["minor_by_site"]["grow"] for r in full)),
                full_cpu_median_ns=median(r["thread_cpu_ns"] for r in full))


def report(rows):
    results = []
    pairs = {}
    for row in rows:
        result = dict(run=row["run_id"], status=row["status"], arm=row["provider_requested"])
        results.append(result)
        if row["status"] != "success":
            continue
        if "site_records" in row:
            records = row["site_records"]
            canonical = json.loads(json.dumps(sites.summarize(records)))
            sites.check(canonical == row["site_summary"], "site summary changed")
            result["sites"] = groups(records)
        if "instrumented" in row and "outer_start_ns" in row:
            pair = pairs.setdefault(row["pair_id"], {})
            sites.check(row["instrumented"] not in pair, "duplicate control")
            pair[row["instrumented"]] = row
    deltas = []
    for name, pair in pairs.items():
        if set(pair) != {False, True}:
            continue
        a, b = pair[False], pair[True]
        sites.check(a["provider_requested"] == b["provider_requested"], "different providers")
        def wall(r):
            return r["outer_end_ns"] - r["outer_start_ns"]
        def busy(r):
            return r["nas_busy_ticks"]*1000/r["clock_hz"]
        deltas.append(dict(pair=name, client_ms=(wall(b)-wall(a))/1e6,
                           busy_ms=busy(b)-busy(a), nas_span_ms=b["nas_span_ms"]-a["nas_span_ms"]))
    return dict(cases=results, paired_on_minus_off=deltas)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch")
    args = parser.parse_args()
    sites.check(args.batch.startswith(("b1-sites-", "pace-")) and args.batch.isascii() and
                args.batch.replace("-", "").isalnum(), "unexpected batch")
    print(json.dumps(report(contrast.rows(contrast.ROOT/args.batch)), allow_nan=False, indent=2))
