"""Descriptive audit of completed requests in R-ML-01. No policy selection.

Run with python3 -B aggregate.py DIR after collection. The input is samples.json.
A mean greater than 128 KiB refutes a hard cap on completed reads. It cannot
identify a plug flush, a merge site, or the largest individual command.
"""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

from learn import R, EMPTY, READ
from reduce import reduce_cell

MEMBERS = ("B", "C")
LABELS = {0: "C4", R: "R", EMPTY: "ZERO", READ: "READ"}
SECTORS_PER_SLOT = 128
SECTORS_PER_JOB_IO = 256


def ratio(a, b):
    return round(a / b, 6) if b else None


def member(d, slots, write_payload):
    reads, merges, sectors, _, writes, wmerges, written = d[:7]
    check = slots * SECTORS_PER_SLOT
    ordinary = sectors - check
    if not reads or ordinary < 0 or written < write_payload:
        raise ValueError("inconsistent member dose")
    # Fractional if ordinary reads cannot be allocated as whole 128 KiB BIOs.
    expected = slots + ordinary / SECTORS_PER_JOB_IO
    excess = written - write_payload
    return dict(
        read_ios=reads, read_merges=merges, read_sectors=sectors,
        check_only=ordinary == 0, ordinary_read_sectors=ordinary,
        ordinary_remainder_sectors=ordinary % SECTORS_PER_JOB_IO,
        check_pct_of_read_sectors=ratio(100 * check, sectors),
        expected_read_inputs=expected, read_input_delta=reads + merges - expected,
        read_mean_KiB=ratio(sectors, 2 * reads),
        write_ios=writes, write_merges=wmerges, write_sectors=written,
        write_mean_KiB=ratio(written, 2 * writes),
        extra_write_sectors=excess, extra_pct_of_writes=ratio(100 * excess, written),
        check_pct_of_read_write_sectors=ratio(100 * check, sectors + written),
        flush_ios=d[15], discard_sectors=d[13])


def phase(boot, cell, index):
    row = reduce_cell(boot["size"], cell)
    kind, _, _, mask = cell["params"]
    tag = boot["start"]["tag"]
    if tag not in ("REF", "C4") or (tag == "REF" and mask):
        raise ValueError("unexpected module or rule")
    policy = "REF" if tag == "REF" else LABELS.get(mask, f"0x{mask:08x}")
    slots, ordinary_ios = row["gates"][0], row["gates"][8]
    write_payload = 64 * SECTORS_PER_JOB_IO if kind >= 3 else 0
    data = {k: member(d, slots, write_payload)
            for k, d in zip(MEMBERS, row["member"], strict=True)}
    expected = 2 * slots + ordinary_ios
    observed = sum(x["read_ios"] + x["read_merges"] for x in data.values())
    if sum(x["expected_read_inputs"] for x in data.values()) != expected:
        raise ValueError("read inputs disagree with guest")
    return dict(boot=boot["name"], order=boot["start"]["mode"], phase=index,
                case=row["case"], policy=policy, mask=mask, members=data,
                expected_read_inputs=expected, read_input_delta=observed - expected,
                payload_write_sectors_per_member=write_payload)


def summary(rows):
    if not rows:
        return dict(n=0)
    ios = sum(x["read_ios"] for x in rows)
    sectors = sum(x["read_sectors"] for x in rows)
    written = sum(x["write_sectors"] for x in rows)
    extra = sum(x["extra_write_sectors"] for x in rows)
    means = [x["read_mean_KiB"] for x in rows]
    return dict(n=len(rows), read_ios=ios, read_merges=sum(x["read_merges"] for x in rows),
                read_sectors=sectors, read_weighted_mean_KiB=ratio(sectors, 2 * ios),
                read_median_of_means_KiB=median(means), min_mean_KiB=min(means),
                max_mean_KiB=max(means), means_gt_128_KiB=sum(v > 128 for v in means),
                means_gt_256_KiB=sum(v > 256 for v in means),
                nonzero_deltas=sum(x["read_input_delta"] != 0 for x in rows),
                nonwhole_allocations=sum(x["ordinary_remainder_sectors"] != 0 for x in rows),
                write_sectors=written, extra_write_sectors=extra,
                extra_pct_of_writes=ratio(100 * extra, written))


def compare(pairs):
    out = {}
    for key in MEMBERS:
        deltas, clean = [], []
        for a, b in pairs:
            x, y = a["members"][key], b["members"][key]
            change = 100 * (x["read_sectors"] * y["read_ios"] /
                            (y["read_sectors"] * x["read_ios"]) - 1)
            deltas.append(change)
            if x["check_only"] and y["check_only"]:
                clean.append(change)
        out[key] = dict(n=len(deltas), n_check_only=len(clean),
                        median_pct=round(median(deltas), 6) if deltas else None,
                        median_pct_check_only=round(median(clean), 6) if clean else None)
    return out


def report(boots):
    phases = []
    matched = defaultdict(dict)
    groups = defaultdict(list)
    for boot in boots:
        for i, cell in enumerate(boot["cells"], 1):
            p = phase(boot, cell, i)
            phases.append(p)
            block = matched[p["case"], p["order"]]
            if p["policy"] in block:
                raise ValueError("duplicate case, order and policy")
            block[p["policy"]] = p
            for key, x in p["members"].items():
                groups["all"].append(x)
                groups[key].append(x)
                groups[p["policy"] + "/" + key].append(x)
    if not phases:
        raise ValueError("no phases")
    paired = {}
    for a, b in (("R", "C4"), ("C4", "REF"), ("R", "REF")):
        pairs = [(g[a], g[b]) for g in matched.values() if a in g and b in g]
        if b == "C4" and any(x["boot"] != y["boot"] for x, y in pairs):
            raise ValueError("R and C4 must share a boot")
        paired[a + "_vs_" + b] = compare(pairs)
    return dict(
        notes=[
            "512-byte sectors. Means use completed requests from member stat deltas.",
            "Expected inputs assume one 64 KiB read per check slot and member, plus whole ordinary 128 KiB reads. Delta = completed + merged - expected.",
            "check_only identifies read sectors equal to the full check dose. Writes may coexist.",
            "Extra writes above replicated payload include possible journal and metadata traffic. The counters do not identify their source.",
            "Weighted means pool sectors and requests. Medians give equal weight to each member phase.",
            "Contrasts are median percent changes in mean read size, matched by case, order and member. REF is a separate boot.",
            "Descriptive only. No inference about merge location, dispatch time, or individual request sizes."
        ],
        n_phases=len(phases),
        phases_with_read_delta=sum(p["read_input_delta"] != 0 for p in phases),
        groups={k: dict(all=summary(rows), check_only=summary([x for x in rows if x["check_only"]]))
                for k, rows in groups.items()},
        paired=paired, phases=phases)


if __name__ == "__main__":
    raw = (Path(sys.argv[1]) / "samples.json").read_bytes()
    result = report(json.loads(raw))
    result["samples_sha256"] = hashlib.sha256(raw).hexdigest()
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
