"""Mechanical necessary checks. A pass here is not an authorization."""
from evaluate import collect,reduce,pairs,check,dump,PANELS
from pathlib import Path
import json,sys

def evaluate(rows):
    results=[]
    for tag in ("C4","LDMIA"):
        for pair in ("C/A","D/B","B/A","D/C"):
            def group(job):
                return [p for p in pairs(rows) if p["tag"]==tag and p["pair"]==pair and p["job"]==job]
            primary=group("long")
            free=group("short")
            late=group("late")
            check((len(primary),len(free),len(late))==(4,4,2),"replication")
            reuse=pair in ("C/A","D/B")
            def n_pass(group):
                return sum(p["service"] and p["matched"] is not False and
                           (p["cpu"] if reuse else p["continuity"]) for p in group)
            def distribution(group):
                return dict(n=len(group),matched=sum(p["matched"] is True for p in group),
                     over_max=sum(p["pct"]["maximum"]>10 for p in group),
                     over_p95=sum(p["pct"]["p95"]>5 for p in group),
                     over_time=sum(max(p["pct"]["app_ms"],p["pct"]["total_ms"])>5 for p in group),
                     cpu5=sum(p["cpu"] for p in group),necessary=n_pass(group))
            # Compare matched replicates against dispersion of the reference.
            spread=[]
            if not reuse:
                for order in ("start","return"):
                    base=[r["p95"] for r in rows if r["tag"]==tag and r["label"]==pair[2]
                          and r["order"]==order and r["job"]=="long"]
                    check(len(base)==2,"reference series")
                    spread.append((max(base)/min(base)-1)*100)
            passed=(n_pass(primary)==4 and n_pass(free)==4 and n_pass(late)==2 and
                    (reuse or all(-p["pct"]["p95"]>max(spread) for p in primary)))
            results.append(dict(tag=tag,pair=pair,primary=distribution(primary),
                free=distribution(free),late=distribution(late),reference_p95_dispersion_pct=spread,
                eligible=passed))
    return results

if __name__=="__main__":
    d=Path(sys.argv[1])
    rows=reduce(json.loads((d/"samples.json").read_text()))
    dump(d/"ranking.json",evaluate(rows))
    gate=reduce(json.loads((d/"gate.json").read_text()),("gate",))
    dump(d/"paced.json",dict(rows=gate,pairs=pairs(gate)))
