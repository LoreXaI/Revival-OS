# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize controlled QK-01 boots, retaining protection exposure separately."""
from collections import Counter, defaultdict
from decimal import Decimal
import json
from pathlib import Path
import sys

from integrated import EVALUATOR, FILES, PROFILES, trial
from sync_reduce import extract, need


def observations(row, receipts):
    lo, hi = row["bounds_ns"]
    runs = defaultdict(list)
    cache, results = {}, {}
    for line in row["lines"]:
        kind, stamp, *fields = line.split()
        if kind == "QKS":
            pid, source, op, *args = fields
            runs[pid].append((int(Decimal(stamp)*10**9), source, op, args))
        else:
            now = int(stamp)
            table = cache if kind == "QKF" else results
            need(now not in table, "ambiguous fan observation")
            table[now] = fields
    ids = [r["id"] for r in receipts]
    need(0 < len(ids) < 32 and len(set(ids)) == len(ids), "receipt window incomplete")
    observed = Counter(r["input_uptime"] for r in receipts)
    stamps, ages, spinning = [], [], []
    counts = Counter()
    for run in runs.values():
        a, source, op, _ = run[0]
        if not lo < a <= hi:
            continue
        need(op == "begin" and source in ("thermal","sample"), "unexpected entry")
        counts["attempt_"+source] += 1
        steps = [(k, args) for t, s, k, args in run if t <= hi]
        need(all(s == source for t,s,_,_ in run), "source drift")
        if steps[-1][0] in ("lock8", "lock9"):
            need(len(steps) == 2 and steps[-1][1] == ["75"], "lock failure")
            counts[steps[-1][0]+"_busy_"+source] += 1
            continue
        if steps[-1][0] != "submit":
            need(a > hi - 30*10**9, "unexplained missing terminal status")
            counts["incomplete_"+source] += 1
            continue
        ops = [k for k,_ in steps]
        need(ops[1] == "admitted" and ops.count("submit") == 1 and
             [v[0] for k,v in steps if k=="disk"] == ["0","1"], "invalid stages")
        counts["submitted_"+source] += 1
        stamp = int(steps[-1][1][0])
        need(stamp not in stamps, "ambiguous submitted uptime")
        stamps.append(stamp)
        counts["matching_input_stamp"] += int(observed[stamp] > 0)
        for k, v in steps:
            if k in ("power","smart"):
                counts[k+"_rc_"+v[1]] += 1
            elif k == "disk":
                counts["refresh_"+v[-1]] += 1
    for now, outcome in results.items():
        if not lo < now*10**9 <= hi:
            continue
        need(outcome in (["ok"],["fallback"]), "fan return")
        counts["fan_"+outcome[0]] += 1
        if now not in cache:
            need(outcome == ["fallback"], "untraced cache")
            continue
        pub, p0, s0, p1, s1 = cache[now]
        age = now-int(pub)
        ages.append(age)
        if outcome == ["ok"]:
            need(0 <= age <= 75, "unexpected accepted publication")
        for power, attr in ((p0, s0), (p1, s1)):
            if power == "spinning" and attr.isdigit():
                spinning.append(now-int(attr))
            else:
                counts["no_spinning_stamp"] += 1
    need(len(ages)>30 and len(stamps)>1, "short run")
    need(all(t in results for t in cache if lo < t*10**9 <= hi-5*10**9), "lost fan result")
    return dict(counts=dict(counts), submitted_s=stamps, max_publication_age_s=max(ages),
                max_sample_age_spinning_s=max(spinning, default=None),
                receipt_modes_at_snapshot=dict(Counter(r["mode"] for r in receipts)),
                receipt_expired_at_snapshot=sum(r["expired"] for r in receipts))


def summarize(work, label):
    folder = work/label
    arm = label.split("-")[1]
    row = extract(folder, "opt" if "fan" in trial.ARMS[arm] else "ref")
    from analyze import web_cycles
    from eth06.observer.idle import reduce
    full = reduce.analyze(folder, 2047, True, fan_reads="fan" in trial.ARMS[arm])
    log = (folder/"console").read_text()
    need(log.count("[nfsd]")==2 and "/samba-s1/smbd -F" in log
         and "rtorrent main" in log and "sensor=ok mC=36000 " in log, "service mix")
    console = log.splitlines()
    history, = [json.loads(s[4:]) for s in console if s.startswith("QKH ")]
    result = observations(row, history["receipts"])
    pic = row["pic_ns"]
    result.update(web=web_cycles(folder),
                  thermal_tasks=dict(Counter(str(c[1]) for c in full["cycles"])),
                  tasks=row["tasks"], pic_cycles=row["pic_cycles"], pic_actions=len(pic),
                  max_pic_gap_ns=max(b-a for a,b in zip(pic,pic[1:])),
                  markers_at_snapshot=[s[4:] for s in console if s.startswith("QKE ")],
                  bounds_ns=row["bounds_ns"], console_trace_sha256=row["source_digests"],
                  pins=row["pins"], exits=row["exits"])
    return result


def report(work):
    pins = json.loads((work/"pins.json").read_text())
    for arm,changes in trial.ARMS.items():
        for key,(path,_,original) in trial.FILES.items():
            value = trial.digest((trial.ROOT/"buildroot"/path).read_bytes()) if key in changes else original
            need(pins[arm][key] == value, "arm pin")
    rows = {p+"-"+a:summarize(work,p+"-"+a) for p in PROFILES for a in trial.ARMS}
    for name, row in rows.items():
        ref = rows["near-ref"]["pins"]
        for path in [*FILES,EVALUATOR]:
            need(ref[path] == row["pins"][path], "functional drift")
    return {"arm_pins":pins, "scope":"QK-01 synthetic 300s, one boot per cell", "fit":False, "cases":rows}


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])),indent=2,sort_keys=True))
