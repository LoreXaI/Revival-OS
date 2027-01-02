# SPDX-License-Identifier: GPL-3.0-or-later
"""READ-04. First MiB of local reads. No network, subprocess or calibration."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

M = 1 << 20
LOCAL = "raid1-read-03/physical-v1/local.json"
LONG = "raid1-read-phy/local-v1/local.json"
SHORT = "raid1-read-phy/local-v1/stop16x64.json"
PINS = {
    LOCAL: "9769817aff22b3e434d3463cda9f0f16122cc3394949737ef7292c33b26970cb",
    LONG: "0a964b85919774a18888645d1d0bd832bf2a9386c22af06a336bbc69f07633e1",
    SHORT: "a90720e76ad592570bc1202f237fe55791bc5dc474d4b5e0d24261075e03e291",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def summary(values):
    return [min(values), round(median(values), 6), max(values)]


def timing(reader):
    steps = reader["step_ns"]
    count = len(steps)
    elapsed = reader["last_ns"] - reader["start_ns"]
    require(reader["ok"] and reader["op"] == "cold" and reader["pre_pages"] == 0
            and reader["close_rc"] == 0 and reader["size_B"] == 5120 * M
            and reader["offset_B"] == 1024 * M, "cold fixture or read failure")
    require(reader["dose_B"] == reader["bytes_B"] == count * M and not reader["tail_ns"]
            and count > 1 and min(steps) > 0 and sum(steps) == elapsed, "incomplete timeline")
    tail = sorted(steps[1:])
    return dict(MiB=count, call_KiB=reader["request_KiB"], total_ms=elapsed/1e6,
                first_ms=steps[0]/1e6, rest_ms=(elapsed-steps[0])/1e6,
                total_MiB_s=round(count*1e9/elapsed, 6),
                rest_MiB_s=round(len(tail)*1e9/(elapsed-steps[0]), 6),
                rest_p99_ms=tail[(99*len(tail)-1)//100]/1e6,
                rest_max_ms=tail[-1]/1e6, peak_mib_1based=steps.index(max(steps))+1,
                reader_cpu_ms=reader["cpu_ns"]/1e6)


def deltas(pre, post, hz):
    lo, hi = pre["disk"], post["disk"]
    def d(k, i):
        return hi[k][i] - lo[k][i]
    return dict(rd0_reads=d("rd0", 0), rd0_sectors=d("rd0", 2),
                rd1_reads=d("rd1", 0), rd0_read_ms=d("rd0", 3),
                rd0_io_ms=d("rd0", 9), md0_read_ms=d("md0", 3),
                iowait_ms=(post["cpu"][4]-pre["cpu"][4])*1000//hz)


def frame(raw):
    disk = {}
    for line in raw.decode().splitlines():
        p = line.split()
        if p[0] == "cpu":
            cpu = list(map(int, p[1:]))
        if p[0] in ("disk", "disk-parent"):
            key = p[1] if p[0] == "disk" else "parent" + p[1][-1]
            disk[key] = list(map(int, p[2:]))
    return dict(cpu=cpu, disk=disk)


def pair(rows):
    a, b = rows[0], rows[-1]
    require(a["profile"] == b["profile"] == "REF" and a["MiB"] == b["MiB"], "REF pair")
    return {k: round(a[k]-b[k], 6) for k in (
        "total_ms", "first_ms", "rest_ms", "reader_cpu_ms", "rd0_io_ms",
        "rd0_read_ms", "md0_read_ms", "iowait_ms")}


def profile(row):
    return {0: "REF" if row["md_KiB"] == 128 else "MD512",
            3: "GROW512", 8: "COMPACT"}[row["mode"]]


def contrast(lots):
    groups = {}
    for lot in lots:
        rows = lot["rows"]
        for i, row in enumerate(rows):
            role = row["profile"]
            if role == "REF":
                role += "_first" if i == 0 else "_last"
            groups.setdefault(role, []).append(row)
    return {k: dict(n=len(v), **{field: summary([r[field] for r in v]) for field in
                               ("first_ms", "total_MiB_s", "rest_MiB_s", "rest_p99_ms",
                                "rest_max_ms", "reader_cpu_ms")}) for k, v in groups.items()}


def public(evidence):
    sources = {}
    for path, digest in PINS.items():
        raw = (evidence/path).read_bytes()
        require(sha(raw) == digest, path)
        sources[path] = json.loads(raw)
    old = []
    for path in (LONG, SHORT):
        for r in sources[path]["rows"]:
            t = timing(r["reader"])
            t.update(lot=r["observed"]["lot"], arm=r["observed"]["arm"], md_KiB=r["ra_before"])
            t.update(deltas(r["pre"], r["stable"], r["hz"]))
            old.append(t)
    return sources[LOCAL], old


def private(lab, lots):
    base = lab/"raid1-read-03/b-phy"
    pins = {}
    def get(path):
        data = path.read_bytes()
        pins[str(path.relative_to(lab))] = sha(data)
        return data
    v1 = get(lab/"raid1-read-02/a/reader/reader.c")
    v2 = get(lab/"diag-v3-final/a/reader/reader.c")
    require(v1.splitlines()[88:] == v2.splitlines()[88:], "reader body")
    reader_pin = sha(get(lab/"diag-v3-final/a/reader/v2/reader-arm"))
    for path in ("diag-v3-final/b/ra-abi/named-exec.c", "raid1-read-phy/b/named-hook.sh",
                 "raid1-read-03/b-phy/binding.py", "raid1-read-03/b-phy/warm03.py",
                 "raid1-read-03/a-phy/score/local03.py"):
        get(lab/path)
    fixture = base/"fixtures/large/raid1-read-03b-c-fixture-large-01"
    create = get(fixture/"create.stdout").decode().splitlines()
    require(any('"op":"verify"' in line and '"ok":true' in line for line in create), "fixture")
    verified_by = float(get(fixture/"create-services-post.stdout").decode().split()[1])
    warm = get(base/"order-a-02-warm/warm.stdout").decode().splitlines()
    require("block_delta 1 8 0" in warm, "one renewal read")
    prev, end, result = None, None, []
    for lot in lots:
        root = base/lot["lot"]
        files = {path: get(root/path) for path in lot["raw_sha256"]}
        require({k: sha(v) for k, v in files.items()} == lot["raw_sha256"], "raw pins")
        plan = json.loads(files["plan.json"])
        require(plan["reader_sha256"] == reader_pin, "reader")
        sources = base/"custody"/root.name[7:-3]
        require(sha(get(sources/"keeper.c")) == plan["keeper_source_sha256"], "keeper")
        get(sources/"ra3.h")
        hz = json.loads(files["proof.json"])["hz"]
        ready = get(root/"baseline.stdout").decode().splitlines()
        power = [int(s.split()[-1]) for s in ready if s.startswith("power ") and " spinning stamp " in s]
        require(len(power) == 2, "power snapshot")
        before = dict(power_spinning_uptime_s=power, established=next(s for s in ready if s.startswith("established ")))
        if not result:
            before["fixture_verified_by_uptime_s"] = verified_by
        if len(result) == 1:
            before["thermal_4KiB_begin_uptime_s"] = float(warm[0].split()[1])
        rows = []
        for i, src in enumerate(lot["rows"], 1):
            reader = json.loads(files[f"reader-{i}-cold.json"])
            evict, probe = [json.loads(get(root/f"reader-{i}-{s}.json")) for s in ("evict", "probe")]
            require(evict["ok"] and probe["ok"] and not (evict["post_pages"] or
                    probe["pre_pages"] or probe["post_pages"]), "evict/probe")
            trace = {p[0]: int(p[1]) for p in (s.split() for s in files[f"ra3-{i}.log"].splitlines())}
            start = reader["start_ns"]
            require(evict["closed_ns"] < probe["closed_ns"] < trace[b"active"] < start
                    < reader["last_ns"] < reader["closed_ns"] < trace[b"end"], "clock order")
            low, high = (frame(files[f"frame-{i}-{s}"]) for s in ("before", "drained"))
            row = timing(reader)
            row.update(deltas(low, high, hz))
            row.update(profile=profile(src), first_grant_MiB=src.get("first_B", 0)/M or None,
                       pages_pre_evict=evict["pre_pages"], active_to_start_ms=(start-trace[b"active"])/1e6,
                       last_to_close_ms=(reader["closed_ns"]-reader["last_ns"])/1e6,
                       start_mono_ns=start)
            if prev:
                row["previous_end_to_start_s"] = (start-end)/1e9
                row["intervening_parent_rw_sectors"] = [
                    [low["disk"][dev][j]-prev["disk"][dev][j] for j in (2, 6)]
                    for dev in ("parent0", "parent1")]
            prev, end = high, reader["last_ns"]
            rows.append(row)
        result.append(dict(lot=root.name, before=before, rows=rows, initial_minus_final=pair(rows)))
    return result, pins


def verify(lots, old, output):
    require(output["public_sha256"] == PINS and old == output["historical"], "historical mismatch")
    for ref, actual in zip(lots, output["current"], strict=True):
        require(ref["lot"] == actual["lot"], "order")
        rows = actual["rows"]
        for src, row in zip(ref["rows"], rows, strict=True):
            require(profile(src) == row["profile"] and row["MiB"] == 264
                    and row["first_ms"] == src["first_ms"] and row["total_ms"] == src["elapsed_ns"]/1e6
                    and row["rest_ms"] == round(row["total_ms"]-row["first_ms"], 6)
                    and row["rest_MiB_s"] == round(263000/row["rest_ms"], 6)
                    and row["total_MiB_s"] == round(src["MiB_s"], 6)
                    and row["rest_p99_ms"] == src["p99_ms"] and row["rest_max_ms"] == src["p100_ms"]
                    and row["iowait_ms"] == src["iowait_ticks"]*10
                    and row["rd0_reads"] == src["members"]["rd0"][0], "public mismatch")
        require(pair(rows) == actual["initial_minus_final"], "contrast")
    require(contrast(output["current"]) == output["min_median_max"], "dispersion")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="candidate wiki/docs/testing/evidence")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--lab", type=Path, help="private out/lab-results")
    mode.add_argument("--verify", type=Path, help="check public fields of first.json")
    args = parser.parse_args()
    lots, old = public(args.evidence)
    if args.verify:
        verify(lots, old, json.loads(args.verify.read_bytes()))
        print("PASS 14 + 16 local reads, public fields only")
    else:
        cur, pins = private(args.lab, lots)
        data = dict(schema="read04-first-v1", public_sha256=PINS, private_sha256=pins,
                    historical=old, current=cur, min_median_max=contrast(cur))
        verify(lots, old, data)
        print(json.dumps(data, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
