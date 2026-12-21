# SPDX-License-Identifier: GPL-3.0-or-later
"""SATA-02. Counterfactual timing, no live inputs. Integer milliseconds.

The target is ONE physical disk. md and USB are distinct block queues.
Inputs are a deterministic script with an initial successful confirmation of
standby at t=0 (outside cost). ATA observations and readers are instantaneous.
An issue is a hint only. The consumer must re-read state; no SMART authorization.
"""
from collections import Counter
import json

THERMAL = 30000
ATA = 60000
CRON = 300000
POLICIES = ("full30", "light30", "oneshot")
OTHER_IOPS = (0, 10, 100, 1000, 10000)
COSTS = ("guard", "full", "light", "ata", "callback", "dispatch", "lost", "invalidate")


def thresholds(now_s, probe_s, publication_s, smart_s):
    """Integer uptime. A single gate, not a reconstruction of fan policy."""
    def age(stamp):
        return now_s-stamp if stamp is not None and 0 <= stamp <= now_s else None
    p, h, s = map(age, (probe_s, publication_s, smart_s))
    return dict(recent_power=p is not None and p < 15,
                publication_ok=h is not None and h <= 75,
                ordinary_smart_ok=s is not None and s <= 300,
                thermal_due=s is not None and s >= 210)


def cost_ms(counts, unit_ms):
    """Require a complete, explicitly supplied table, no default price."""
    import math
    if set(unit_ms) != set(COSTS) or not all(type(v) in (float, int) and
                                            math.isfinite(v) and v >= 0 for v in unit_ms.values()):
        raise ValueError("unit costs")
    return sum(counts[k]*unit_ms[k] for k in COSTS)


def break_even(ref, hook):
    """Sum(coeff[k]*unit_ms[k]) / callbacks = maximum mean callback cost."""
    if ref["policy"] == "oneshot" or hook["policy"] != "oneshot" or ref["input"] != hook["input"]:
        raise ValueError("different experiment")
    a,b = ref["counts"],hook["counts"]
    return dict(credit_units={k:a[k]-b[k] for k in COSTS if k!="callback"},
                divisor=b["callback"] or None)


def simulate(events, policy, *, end=180000, cron=15000, other_iops=0, dispatch_ms=0,
             skipped=(), failed=(), bus="7042"):
    """events (time,kind). Equal time: scripted order, dispatch, then cron+thermal.
    Read/write issue tagged with a unique id, e.g. (25,'issue:a'), (90,'done:a').
    'up' and 'down' are hidden physical transitions, never trigger a poll.
    """
    if policy not in POLICIES or bus not in ("7042","soc"):
        raise ValueError("policy/bus")
    if any(type(n)!=int or n<0 for n in (dispatch_ms,other_iops,end,cron)) or not end or cron>=CRON:
        raise ValueError("schedule")
    if end%1000:
        raise ValueError("whole seconds")
    events=tuple(events)
    skipped,failed=tuple(skipped),tuple(failed)
    if any(type(t)!=int or not 0<t<=end for t in skipped+failed):
        raise ValueError("fault time")
    thermal=set(range(THERMAL,end+1,THERMAL))
    sample=set(range(cron or CRON,end+1,CRON))
    fixed=set(range(ATA,end+1,ATA)) if policy!="full30" else set()
    timeline={t:[] for t in thermal|sample|fixed}
    for t,op in events:
        if type(t)!=int or not 0<t<=end:
            raise ValueError("event time")
        timeline.setdefault(t,[]).append(op)
    hook=policy=="oneshot"
    c=dict.fromkeys(COSTS,0)
    if hook:
        c["callback"]=other_iops*(end//1000)
    state,known="standby","standby"
    generation=1
    confirmed=0
    issued={}
    done=[]
    changes=[]
    log=[]
    gaps=[]
    pending=None
    armed=True
    dirty=maintenance=False
    def invalidate():
        nonlocal pending,dirty,armed
        c["invalidate"]+=1
        pending=None
        armed=False
        dirty=True

    for t in sorted(set(timeline)|{t+dispatch_ms for t in timeline if t+dispatch_ms<=end}):
        for op in timeline.get(t,()):
            k,sep,key=op.partition(":")
            if k in ("issue","lost","done","flush","discard","passthrough"):
                if not key:
                    raise ValueError("missing request id")
                if k=="done":
                    x=issued[key]
                    if "done" in x:
                        raise ValueError("duplicate completion")
                    x["done"]=t
                    if x["generation"]==generation and x["kind"] in ("issue","lost"):
                        done.append(x)
                    continue
                if key in issued:
                    raise ValueError("duplicate issue")
                x=issued[key]=dict(issue=t,kind=k,generation=generation)
                if hook:
                    c["callback"]+=1
                    if k=="lost":
                        c["lost"]+=1
                    elif armed and k=="issue":
                        pending=(t+dispatch_ms,generation)
                        x["latched"]=True
                        armed=False
            elif op in ("md","usb","peer"):
                if hook:
                    c["callback"]+=1
            elif op=="replace":
                generation+=1
                state=known="unknown"
                confirmed=None
                done.clear()
                invalidate()
            elif op in ("up","down"):
                state="spinning" if op=="up" else "standby"
                changes.append(dict(t=t,state=state,generation=generation))
            elif op in ("maintenance","normal"):
                maintenance=op=="maintenance"
                dirty=True
            elif op=="overflow":
                if hook:
                    c["lost"]+=1
                    invalidate()
            else:
                raise ValueError(op)
        event=pending==(t,generation)
        if not (event or t in thermal or t in sample or t in fixed):
            continue
        if event:
            c["dispatch"]+=1
            pending=None
        c["guard"]+=1
        if t in skipped:
            invalidate()
            log.append(dict(t=t,skip=True))
            continue
        changed=bool(done)
        # Re-read per-generation counters. Neither pending NCQ nor flush/discard
        # nor md aggregate nor an ATA reply is a completed data I/O on this disk.
        for x in done:
            x["counter_seen"]=t
        done.clear()
        recent=confirmed is not None and t//1000-confirmed//1000<15
        full=(policy=="full30" or event or changed or dirty or maintenance or
              t in fixed or t in sample or known!="standby")
        c["full" if full else "light"]+=1
        probe=full and (not recent or changed or dirty or event or
                        known=="unknown" or t in fixed)
        if probe:
            c["ata"]+=1
            known="unknown" if t in failed else state
            if known!="unknown":
                if confirmed is not None:
                    gaps.append(t-confirmed)
                confirmed=t
                if changes:
                    x=changes[-1]
                    if x["generation"]==generation and "confirmed" not in x:
                        x["confirmed"]=t
                for x in issued.values():
                    if x["generation"]==generation:
                        x.setdefault("ata_after_issue",t)
            dirty=known=="unknown"
        # Pending delivery can be superseded by a poll only with a real
        # confirmation. A failed check keeps the fallback armed for next poll.
        if hook and probe and known!="unknown":
            armed=known=="standby"
            pending=None
        log.append(dict(t=t,event=event,cron=t in sample,thermal=t in thermal,
                        fixed=t in fixed,changed=changed,full=full,ata=probe,
                        known=known,generation=generation))
    return dict(policy=policy,input=dict(events=events,bus=bus,end=end,cron=cron,
                other_iops=other_iops,dispatch_ms=dispatch_ms,skipped=skipped,failed=failed),
                counts=c,log=log,issued=issued,changes=changes,confirmation_gaps_ms=gaps,
                pending=pending is not None,tail_ms=None if confirmed is None else end-confirmed)


def scenarios(t):
    return {
        "quiet":[],
        "md-read":[(t,"md"),(t,"issue:a"),(t+1,"up"),(t+100,"done:a")],
        "peer-only":[(t,"md"),(t,"peer")],
        "maintenance":[(t,"maintenance"),(t,"md"),(t,"issue:a"),(t+1,"up"),
                       (t+500,"done:a"),(t+31000,"normal")],
        "direct":[(t,"issue:a"),(t+10,"up"),(t+40,"done:a")],
        "diagnostic-bypass":[(t,"up")],
        "diagnostic-visible":[(t,"passthrough:a"),(t+1,"up"),(t+5,"done:a")],
        "usb":[(t,"usb")],
        "ncq":[(t,"issue:a"),(t,"issue:b"),(t+2,"up"),(t+10,"done:b"),(t+31000,"done:a")],
        "discard-flush":[(t,"flush:a"),(t,"discard:b"),(t+2,"done:b"),(t+3,"done:a")],
        "lost":[(t,"lost:a"),(t+10,"up"),(t+100,"done:a")],
        "overflow":[(t,"issue:a"),(t,"overflow"),(t+10,"up"),(t+100,"done:a")],
        "replace":[(t,"issue:a"),(t,"replace"),(t+2,"down"),(t+100,"done:a")],
        "silent":[(t,"up"),(t+61000,"down")],
        "silent-pulse":[(t,"up"),(t+2,"down")],
        "skip":[(t,"up")],
        "ata-error":[(t,"up")],
    }


def sweep():
    # Factor out background IOPS: it affects callback counts only. No timing
    # inference under saturation. Include exact equality and +/- 1 ms.
    for bus in ("7042","soc"):
        for t in (1,14999,15000,16001,29999,30000,30001,59999,60000,60001):
            for cron in (0,14999,15000,16000,29999,30000,30001):
                for name,events in scenarios(t).items():
                    opts=dict(bus=bus,cron=cron,skipped=(60000,) if name=="skip" else (),
                              failed=(60000,) if name=="ata-error" else ())
                    yield name,[simulate(events,p,**opts) for p in POLICIES]


def summary():
    totals=Counter()
    maxima={}
    missing=Counter()
    for name,runs in sweep():
        for r in runs:
            p=r["policy"]
            totals[p]+=1
            a=maxima.setdefault(p,dict(ata_gap=0,post_issue=0,post_completion=0,persistent=0))
            a["ata_gap"]=max([a["ata_gap"]]+r["confirmation_gaps_ms"])
            for x in r["issued"].values():
                if "ata_after_issue" in x:
                    a["post_issue"]=max(a["post_issue"],x["ata_after_issue"]-x["issue"])
                else:
                    missing[p+"/unconfirmed_issue"]+=1
                if "counter_seen" in x:
                    a["post_completion"]=max(a["post_completion"],x["counter_seen"]-x["done"])
            for x in r["changes"]:
                if "confirmed" in x:
                    if name not in ("skip","ata-error","silent-pulse"):
                        a["persistent"]=max(a["persistent"],x["confirmed"]-x["t"])
                else:
                    missing[p+"/"+name]+=1
    quiet={}
    for iops in OTHER_IOPS:
        a,b,h=[simulate([],p,cron=16000,other_iops=iops) for p in POLICIES]
        quiet[iops]=dict(counts=[r["counts"] for r in (a,b,h)],
                         versus_full=break_even(a,h),versus_light=break_even(b,h))
    return dict(rows=totals,observed_max_ms=maxima,missing=missing,
                quiet_180s=quiet,fit_allowed=False)


if __name__=="__main__":
    print(json.dumps(summary(),indent=2,sort_keys=True))
