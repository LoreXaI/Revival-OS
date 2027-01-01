# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline replay. No timers, device or network access."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from .policy import CASES, VARIANTS, alternatives, replay, stop_sweep

EVIDENCE = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence"
OUT = EVIDENCE / "raid1-read-03/v1"
PUBLIC = {
    "h3-timing/v1/storage.json": "2b63a1d184cda963d0b2d6ffc8b1169880eb3cdd4f2cd1744917f21bb11b2503",
    "sim09/v1/idle.json": "7b42e173a563c6d71fb110890bb6db7ba7c34831eecd4853912eaebe7f632305",
    "opt-04/final-v1/replay.json": "b764bdc6bc89a2ba4888638c0071101b78ecaa2e4806a2f918c473d00e97c793",
    "diag-v3/final-v1/duration.json": "2893a931316a26f23d80327804488f9811f5162dba919f277cd55eee1e695111",
}
LAB = {
    "diag-v3-final/c/one/bridge3/run/console":
        "8cf195311d1049060823ec4a902a4add9c483032d267c99b64cb3e515e311211",
    "smart-final-01/a/builtin-results.json":
        "1a66007dabfc99bcd4e3533c5c2f5b0f26fe39d4c2ccf2ad497e9292e7a7ced8",
    "smart-final-01/b/run-09-02/receipt-once-02/outcome.json":
        "404a7ddbeef32599ce8863f1ec82eefdc8cb531083a4be7916fa4669219c4abf",
    "smart-final-01/c/combined-8/p1.json":
        "57705fb9cb666ac8685d0c02a26f2ca5d3d94c742a1c18d054b8edac48005414",
}


def source(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"source mismatch {path.name}")
    return raw if path.name == "console" else json.loads(raw)


def background(legs):
    result = {}
    for arm in ("h3-before", "trial", "h3-after"):
        row = legs[arm]
        counts = row.get("counts", row.get("counters_by_role"))
        result[arm] = dict(span_s=row.get("span", row.get("seconds")),
                          ticks=row["ticks"],
                          events={k: sum(c[k] for c in counts) for k in counts[0]})
    return result


def extract(root):
    trace, builtin, opt, p1 = (source(root/name, pin) for name, pin in LAB.items())
    # Keep only streak boundaries after the last grant. No PIDs or device data.
    groups, breaks = [], []
    last_idx = 0
    for line in trace.splitlines():
        if not line.startswith(b"EV "):
            continue
        event, _, idx, _, target, begin, _, total = map(int, line.split()[1:])
        if total != 202 or event not in (4, 5):
            continue
        if event == 4 or idx != target:
            breaks.append(idx-(target or last_idx))
        last_idx = idx
        if event == 5:
            if idx != target:
                groups.append([idx, idx])
            if begin != groups[-1][0] or (idx == target and idx != groups[-1][1]+32):
                raise ValueError("unexpected marker progression")
            groups[-1][1] = idx
    return dict(pins=LAB, installed_p1=p1["p1"], builtin=background(builtin["legs"]),
                opt=background(opt["phases"]["legs"]), bridge3_streaks=groups,
                bridge3_break_and_restart_offsets=breaks)


def contrast(rows, kind, a, b):
    x, y = rows[f"{kind}/{a}"], rows[f"{kind}/{b}"]
    if (x["md_kib"], y["md_kib"]) != (128, 512) or x["main_mib"] != y["main_mib"]:
        raise ValueError("unmatched arms")
    ref = x["metrics"]["throughput_Bps"]/2**20
    md = y["metrics"]["throughput_Bps"]/2**20
    delta = {k: y["raw"][k]-x["raw"][k]
             for k in ("NET_RX", "NET_TX", "irq7042", "rd0_reads", "rd1_reads",
                       "rd0_sectors", "rd1_sectors")}
    for k in ("step_p99_ns", "first_ns", "frame_busy_ms_MiB", "extra_kib"):
        delta[k] = round(y["metrics"][k]-x["metrics"][k], 6)
    delta["mib_s"] = round(md-ref, 6)
    result = dict(pair=[a, b], ref_mib_s=round(ref, 6), md512_mib_s=round(md, 6),
                  delta=delta)
    if kind == "local":
        target = ref + .75*(md-ref)
        result["target_mib_s"] = round(target, 6)
        result["required_fraction_at_md512_cost"] = round(.75*md/target, 6)
        # Counterfactual only. Charge 256 and unobserved segments at MD128 cost.
        budget = {}
        for arm in ("GROW512", "ADAPTIVE"):
            pages = replay(arm, CASES[kind])["useful512_pages"]
            f = pages/CASES[kind].pages
            budget[arm] = round(x["main_mib"]*1000*(1/target-(1-f)/ref-f/md), 3)
        result["conditional_extra_time_budget_ms"] = budget
    return result


def report(inputs):
    rows, idle, smart, guest = (source(EVIDENCE/name, pin) for name, pin in PUBLIC.items())
    results = {}
    for kind in ("local", "stop16x64", "single", "tandem"):
        reverse = (7, 6) if kind in ("local", "stop16x64") else (5, 4)
        aa = [rows[f"{kind}/{n}"]["metrics"]["throughput_Bps"]/2**20 for n in (0, 1)]
        results[kind] = dict(aa_span_mib_s=round(abs(aa[0]-aa[1]), 6),
                             comparisons=[contrast(rows, kind, *pair)
                                          for pair in ((2, 3), reverse)])
    spans = [end-start for start, end in inputs["bridge3_streaks"]]
    grants, counts = 0, {}
    for w in guest["windows"]:
        grants += w["grants"]
        counts[str(w["to_B"]//2**20)] = grants
    receipt = {}
    for label in ("builtin", "opt"):
        receipt[label] = {}
        for arm, row in inputs[label].items():
            probes = row["events"]["power_probes"]
            receipt[label][arm] = dict(health_ms=10*sum(row["ticks"].values()),
                                        power_ms_per_probe=10*row["ticks"]["power_probe_ticks"]/probes)
    return dict(
        pins=PUBLIC, profile_p1=inputs["installed_p1"], physical_history=results,
        background=dict(bfbc_h3_closed=idle["ordinary_closed"],
                        bfbc_h3_test=smart["physical_h3"]["long"],
                        separate_ram_trials=receipt,
                        synthetic_arm926_full=smart["arm926_synthetic"]["sf_warm_full"],
                        combined_8_busy_pct=None, applied_cpu_correction_ms=0),
        guest_history=dict(cumulative_by_mib=counts, nominal512_mib=grants/2,
                           spans_after_last=len(spans), max_distance_pages=max(spans),
                           spatial_resets={str(n): sum(abs(d) > n for d in
                                           inputs["bridge3_break_and_restart_offsets"])
                                           for n in (64, 96)},
                           temporal_resets=None,
                           spans_reaching_pages={str(n): sum(s >= n for s in spans)
                                                 for n in (512, 1024, 4096, 4160)},
                           sustained_grants_after_117=grants-counts["117"]),
        sensitivity=alternatives(), cut_points=stop_sweep(), fit=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", type=Path, help="re-extract from pinned local originals")
    parser.add_argument("--out", type=Path, help="new directory, otherwise compare published bytes")
    args = parser.parse_args()
    inputs = extract(args.lab) if args.lab else json.loads((OUT/"inputs.json").read_bytes())
    matrix = {name: dict(geometry=asdict(case), arms={v: replay(v, case) for v in VARIANTS})
              for name, case in CASES.items()}
    files = {"inputs": inputs, "report": report(inputs), "matrix": matrix}
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        raw = (json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()
        dst = (args.out or OUT)/(name+".json")
        if args.out:
            dst.write_bytes(raw)
        elif dst.read_bytes() != raw:
            raise SystemExit(f"mismatch {name}")
        print(name, sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
