# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional isolated shadow experiment. No edits to sata.py or its cadence.

Assumes observation does not perturb time, device or admission of regular
visits. Baseline cache stays private. A supplementary reply never refreshes
that cache. Preserve both the last counter snapshot and every original poll.
"""
import csv
import sys
from collections import Counter, defaultdict

if __package__:
    from . import latency, sata
else:
    import latency, sata


def shadow(base):
    """Model the extra path against a fixed light30 control on the same script."""
    if base["policy"] != "light30":
        raise ValueError("need a light30 baseline")
    spec = base["input"]
    slots = {p["t"]:p for p in base["log"]}
    script = defaultdict(list)
    for t,op in spec["events"]:
        script[t].append(op)
    delay = spec["dispatch_ms"]
    timestamps = set(slots) | set(script) | {t+delay for t in script if t+delay <= spec["end"]}
    totals = Counter(callback=spec["other_iops"]*(spec["end"]//1000))
    generation = 1
    state = "standby"  # hidden; only read at an explicit ATA operation
    armed, watch = True, False
    due = None
    flight = set()
    delta = 0
    changes, checks = [], []
    for t in sorted(timestamps):
        for op in script[t]:
            k,_,key = op.partition(":")
            if k in ("md","peer","usb","flush","discard","passthrough","issue","lost"):
                totals["callback"] += 1
            if k in ("issue","lost"):
                flight.add(key)
                if k=="issue" and armed:
                    armed,watch,due = False,True,t+delay
            elif k=="done" and key in flight:
                flight.remove(key)
                delta += 1
            elif k=="replace":
                generation += 1
                flight.clear()
                delta = 0
                state = "unknown"
                armed,watch,due = False,True,None
            elif k=="overflow":
                armed,watch,due = False,True,None
            elif k in ("up","down"):
                state = "spinning" if k=="up" else "standby"
                changes.append(dict(t=t,generation=generation,state=state))
        regular = slots.get(t)
        event = due==t
        if not (event or regular):
            continue
        if event:
            due = None
            totals["dispatch"] += 1
        if t in spec["skipped"]:
            armed,watch,due = False,True,None
            checks.append(dict(t=t,skip=True))
            continue
        baseline_ata = bool(regular and regular["ata"])
        recheck = bool(regular and watch)
        if recheck:
            totals["rechecks"] += 1
            totals["inflight"] += int(bool(flight))
            totals["delta"] += int(bool(delta))
        if regular:
            # A diagnostic visit never advances the regular snapshot.
            latency.check(regular["changed"] == bool(delta), "baseline counters disturbed")
        if baseline_ata or event or recheck:
            if not baseline_ata:
                totals["extra_ata"] += 1
                totals["extra_visit"] += int(not regular)
            reply = "unknown" if t in spec["failed"] else state
            if baseline_ata:
                latency.check(reply == regular["known"], "baseline ATA disturbed")
            checks.append(dict(t=t,regular=bool(regular),event=event,
                               recheck=recheck,inflight=len(flight),delta=delta,
                               baseline_ata=baseline_ata,reply=reply))
            if reply!="unknown":
                if changes and changes[-1]["generation"]==generation:
                    changes[-1].setdefault("confirmed",t)
                # Retain an outstanding watch until no R/W request is in flight.
                if not flight:
                    watch,due = False,None
                armed = reply=="standby" and not watch
            else:
                armed,watch = False,True
        if regular:
            delta = 0
    return dict(changes=changes,checks=checks,cost=totals,watch=watch)


def difference(before, after):
    """One sign per transition. Missing is never treated as zero latency."""
    signs = Counter()
    for x,y in zip(before,after,strict=True):
        latency.check(all(x[k]==y[k] for k in ("t","generation","state")), "change mismatch")
        if "confirmed" not in x:
            signs["gained" if "confirmed" in y else "both_missed"] += 1
        elif "confirmed" not in y:
            signs["missed"] += 1
        else:
            d = y["confirmed"]-x["confirmed"]
            signs["late" if d>0 else "early" if d<0 else "same"] += 1
            signs["max_added_ms"] = max(signs["max_added_ms"],d)
    return signs


def matrix():
    totals = defaultdict(Counter)
    for _,(_,original,_) in sata.sweep():
        for d in latency.DISPATCH:
            spec = dict(original["input"],dispatch_ms=d)
            base = sata.simulate(policy="light30",**spec)
            trial = shadow(base)
            row = totals[d]
            row["scripts"] += 1
            row["base_ata"] += base["counts"]["ata"]
            row.update(trial["cost"])
            signs = difference(base["changes"],trial["changes"])
            row["max_added_ms"] = max(row["max_added_ms"],signs.pop("max_added_ms",0))
            row.update(signs)
    keys = ("scripts","early","same","late","gained","missed","both_missed","max_added_ms",
            "callback","dispatch","base_ata","extra_ata","extra_visit","rechecks","inflight","delta")
    for d,counts in sorted(totals.items()):
        yield dict(dispatch_ms=d,**{k:counts[k] for k in keys})


def controls():
    for item in latency.witnesses():
        a,b = item["pair"]
        args = dict(events=item["events"],cron=item["cron_ms"],dispatch_ms=item["dispatch_ms"])
        # Preserve the deliberate asymmetry in the blocked_deadline control.
        skips = (60000,) if item["case"]=="blocked_deadline" else (
                (30000,) if item["case"]=="common_skip" else ())
        trial = shadow(sata.simulate(policy="light30",skipped=skips,**args))
        x = trial["changes"][0]
        yield dict(case=item["case"],dispatch_ms=item["dispatch_ms"],
                   light_ms=a["observations"]["confirmed"][0],
                   oneshot_ms=b["observations"]["confirmed"][0],
                   shadow_ms=x["confirmed"]-x["t"],extra_ata=trial["cost"]["extra_ata"],
                   rechecks=trial["cost"]["rechecks"])


if __name__=="__main__":
    if sys.argv[1:] not in ([],["--controls"]):
        raise SystemExit("use --controls or no argument")
    rows = list(controls() if sys.argv[1:] else matrix())
    csvout = csv.DictWriter(sys.stdout,fieldnames=rows[0],lineterminator="\n")
    csvout.writeheader()
    csvout.writerows(rows)
