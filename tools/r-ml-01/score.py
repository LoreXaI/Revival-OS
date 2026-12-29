"""Replay the closed-loop panels. Train/select first, freeze, then test."""
import csv
import io
import json
import sys
from pathlib import Path
import learn
from boot import matrix
from reduce import acquire, reduce_cell

FOLDS = {64: "train", 128: "select", 256: "geometry", 512: "test"}
LABEL = dict(zip(learn.MANUAL, ["C4", "R", "ZERO", "READ"]))


def check(ok, why):
    if not ok:
        raise ValueError(why)


def training(rows):
    out=io.StringIO()
    w=csv.DictWriter(out,fieldnames=("fold","order","case","mask",*learn.METRICS),
                     extrasaction="ignore",lineterminator="\n")
    w.writeheader()
    w.writerows(x for x in rows if x["fold"] in ("train","select"))
    return out.getvalue()


def select(rows):
    return learn.solve(csv.DictReader(io.StringIO(training(rows))))


def panels(boots,partial=False):
    rows=[]
    for boot in boots:
        size=boot["size"]
        mb,rem=divmod(size+128,2048)
        fold="ref" if boot["start"]["tag"]=="REF" else FOLDS[mb]
        order=boot["start"]["mode"]
        check(rem==0 and order in ("start","return"), "session")
        winner=select(rows)["winner_mask"] if fold=="test" else None
        planned=matrix(fold,mb,winner)
        if order=="return":
            planned.reverse()
        check(planned==[tuple(c["params"]) for c in boot["cells"]],"panel")
        for c in boot["cells"]:
            row=reduce_cell(size,c)
            states=c["STATES"][0]
            hist={v:sum((x&31)==v for x in states) for v in sorted(set(x&31 for x in states))}
            fixed={LABEL.get(m,str(m)):sum(n for v,n in hist.items() if m>>v&1) for m in learn.rules()}
            rows.append(dict(row,order=order,fold=fold,boot=boot["name"],hist=hist,fixed=fixed))
    for fold in FOLDS.values():
        members={x["boot"] for x in rows if x["fold"]==fold}
        workers={b["start"]["kit"]["worker"] for b in boots if b["name"] in members}
        known_pilot = {"64d95e9a541bd071dce50e2c32a936af9a5cf3aa12dff0d7237535fc37c4dee9",
                       "dafa845d54fcb521ab369ab4e844c346fbdf15f2a0912b56a25779efeda20a82"}
        check(len(workers)<=1 or (fold=="geometry" and workers==known_pilot), "worker identity")
    if not partial:
        for fold in FOLDS.values():
            check({x["order"] for x in rows if x["fold"]==fold}=={"start","return"},fold)
    check(len({(r["fold"],r["order"],r["case"],r["mask"]) for r in rows})==len(rows),"duplicate")
    return rows


def contrast(a,b):
    def delta(x,y):
        return 100*(x/y-1)
    metrics={key:delta(a[key],b[key]) for key in learn.METRICS}
    metrics["service"]=delta(b["app_ms"],a["app_ms"])
    if len(a["actors"])>1:
        for key in ("p95","max","ms"):
            metrics["other_"+key]=delta(a["actors"][1][key],b["actors"][1][key])
    ok=(metrics["service"]>=5 or metrics["p95"]<=-5) and all(
        v<=(10 if key.endswith("max") else 5) for key,v in metrics.items() if key!="service")
    divergent=any((a["mask"]^b["mask"])>>x&1 for x in a["hist"].keys()|b["hist"].keys())
    first=delta(a["actors"][0]["ms"],b["actors"][0]["ms"])
    return dict(pct={k:round(v,3) for k,v in metrics.items()},passes=ok and divergent,
                first_ms_pct=round(first,3),both_jobs_ok=ok and first<=5,
                different_on_support=divergent)


def score(boots):
    rows=panels(boots)
    win=select(rows)
    target=win["winner_mask"]
    manual=win["manual_mask"]
    groups={}
    for x in rows:
        key=x["fold"]+"/"+x["case"]+"/"+x["order"]
        groups.setdefault(key,{})[x["mask"]]=x
    verdict={}
    for key,group in groups.items():
        if not key.startswith("test/"):
            continue
        tests={}
        for m in (target,learn.EMPTY,learn.READ,learn.R):
            criteria={}
            for ref in dict.fromkeys((0,learn.R,manual,learn.EMPTY)):
                if ref!=m:
                    criteria[LABEL[ref]]=contrast(group[m],group[ref])
            tests[LABEL.get(m,"ML")]=criteria
        verdict[key]=tests
    return dict(rows=rows,test=verdict,
        eligible={k:all(t["passes"] for v in verdict.values() for t in v[k].values())
                  for k in ("ML","ZERO","READ","R")})


def dump(filename,obj):
    filename.write_text(json.dumps(obj,sort_keys=True,allow_nan=False,indent=2)+"\n")


if __name__=="__main__":
    cmd,dest,*args=sys.argv[1:]
    out=Path(dest)
    if cmd=="replay":
        boots=json.loads((out/"samples.json").read_text())
        rows=panels(boots)
        check(training(rows)==(out/"train.csv").read_text(),"training")
        for path,obj in [("choice.json",select(rows)),("summary.json",score(boots))]:
            check(json.loads(json.dumps(obj))==json.loads((out/path).read_text()),path)
        print(len(boots),len(rows),"PASS")
    elif cmd in ("collect","freeze","audit"):
        boots=[acquire(Path(p)) for p in args]
        rows=panels(boots,cmd!="collect")
        if cmd=="freeze":
            check(all(x["fold"]!="test" for x in rows),"test opened")
            for f in ("train","select"):
                check({x["order"] for x in rows if x["fold"]==f}=={"start","return"},f)
            check(not (out/"choice.json").exists(),"already selected")
            (out/"train.csv").write_text(training(rows))
            dump(out/"choice.json",select(rows))
        elif cmd=="collect":
            check(json.loads(json.dumps(select(rows)))==json.loads((out/"choice.json").read_text()),"freeze")
            dump(out/"samples.json",boots)
            dump(out/"summary.json",score(boots))
        else:
            for x in rows:
                print(x["case"],x["mask"],x["app_ms"],x["total_ms"],x["gates"][17],len(x["positions"]))
    else:
        raise ValueError(cmd)
