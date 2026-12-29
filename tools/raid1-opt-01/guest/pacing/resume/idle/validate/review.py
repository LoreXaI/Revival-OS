"""Independent v10 checks for the fixed guest configuration, two orders."""
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
import sys
import peer
from report import require, vector, decode, base, phase, ORDERS, p95, metrics, V6

HERE = Path(__file__).resolve().parent
V8 = V6.parent.parent/"v8/samples.json"
FIELDS = ["zero","query","release","next","eligible","first","delivered_at_query",
          "delivered_at_next","read_returned_at_next","blocks_before_delivery"]


def one(lines, plan, corrected):
    post = plan[-1]
    events = []
    mapped = list(lines)
    if plan[2]:
        n, = vector(lines[72],"EVENTS")
        for i in range(73,73+n):
            t,k,v = vector(lines[i],"E")
            events.append((t,k,v))
            if k == 7:
                require(v==post,"action")
                if post==18:
                    mapped[i]=f"E {t} 7 4"
    missing = 64-sum(k==14 for t,k,v in events) if plan[2] else 0
    if missing:
        # Some reads start before MD enables the recorder. Only test completion
        # and suppression in these windows. Never manufacture missing BIOs.
        require(corrected and post==18 and missing in (1,2), "missing bio")
        require(n<16384 and sum(k==15 for t,k,v in events)==2*(64-missing),"end count")
        out = phase(mapped[:72]+mapped[73+n:], (*plan[:-1],4),False)
    else:
        out = phase(mapped,(*plan[:-1],4 if post==18 else post),True)
    result = dict(post=post,probe=plan[2],intervals_ns=out["intervals_ns"],
                  **{k:out[k] for k in ("busy","reader_ms","reader_MiB_s","wall_ms","p95_ms","max_ms")})
    if not events:
        return result
    changes = [(t,v) for t,k,v in events if k==70]
    require(any(v==2 for t,v in changes)==corrected,"comm")
    result["third_choices"] = sum(v==2 for t,v in changes)
    gates = [i for i,(_,k,_) in enumerate(events) if k==31]
    stops = [i for i,(_,k,_) in enumerate(events) if k==7]
    require(len(gates)==(len(stops) if post else 0),"poll")
    result["cuts"] = []
    result["missing_submit"] = missing
    if missing:
        require(len(stops)==out["at_drain"],"coverage")
        require(all(i<j and not any(k in (2,70) for t,k,v in events[i+1:j])
                    for i,j in zip(gates,stops)), "suppressed handoff")
        result["suppressed"] = sum(bool(events[i][2]&6 or not (events[i][2]&1)) for i in gates)
        return result
    for j,(end,q) in enumerate(zip(stops,out["events"],strict=True)):
        if not q["during"]:
            continue
        i = gates[j] if post else end
        t,_,bits = events[i]
        eligible = int(bool(post and ((bits & 6) or not (bits & 1))))
        choices = [v for u,k,v in events[i+1:end] if k==70]
        require(not choices or (post==4 and eligible), "unexpected switch")
        require(bool(choices)==bool(q["switch_in_action"]), "scheduler")
        delivery = out["ordinary"]["delivery"]
        result["cuts"].append([q["zero"],t,q["release"],q["next_call_ns"],eligible,
            choices[0] if choices else 0,sum(u<=t for u in delivery),
            sum(u<=q["next_call_ns"] for u in delivery),q["read_returns_before_call"],
            q["calls_before_delivery"]])
    return result


def collect(root,name,order):
    folder = root/name/(order+"C4")
    receipts = json.loads((folder/"end.json").read_text())
    require(receipts=={f:base.sha(folder/f) for f in ("start.json","console")},"receipts")
    m = json.loads((folder/"start.json").read_text())
    kernel = (HERE/"third.sha256").read_text().splitlines()[-1].split()[0]
    pins = {s.split()[1]:s.split()[0] for s in (base.HERE/"modules.sha256").read_text().splitlines()}
    require(m["boot"]["kernel"]==kernel and m["tag"]=="C4" and m["mode"]==order and
            m["kit"]["raid1.ko"]==pins["C4.ko"] and m["kit"]["note"]==pins["C4.note"] and
            m["kit"]["timeline"]=="4f21a86aa876bc8e2c03acc5e3d836a2c78cc2f78a25947978dfbacb4865a659","identity")
    design = peer.matrix(order)
    expected = "".join(" ".join(map(str,row))+"\n" for row in design)
    require(m["kit"]["phases"]==sha256(expected.encode()).hexdigest(),"matrix")
    raw = (folder/"console").read_text()
    for marker in ("FINISH rc=0","IDENTITY C4",f"VERIFIED C4 {order} raid1 2 1.0"):
        require(raw.count(marker)==1, marker)
    require([int(s.split()[1]) for s in raw.splitlines() if s.startswith("POST ")]==[p[-1] for p in design],"selector")
    lines = decode(raw)
    pos = [i for i,l in enumerate(lines) if l.startswith("RUN ")]+[len(lines)]
    require(len(pos)==7 and pos[0]==0, "rows")
    return dict(order=order,series=name,kernel=kernel,script=m["kit"]["phases.sh"],receipts=receipts,
                rows=[one(lines[a:b],p,name=="peer") for a,b,p in zip(pos[:-1],pos[1:],design,strict=True)])


def actions(cuts):
    decisions = [dict(zip(FIELDS,c,strict=True)) for c in cuts]
    issued = [c for c in decisions if c["eligible"]]
    if not issued:
        return dict(drains=len(cuts))
    gaps = [b["delivered_at_query"]==a["delivered_at_query"] for a,b in zip(issued,issued[1:])]
    longest = current = 1
    for same in gaps:
        current = current+1 if same else 1
        longest=max(current,longest)
    waits = [c["next"]-c["query"] for c in issued]
    require(min(waits)>=0,"time")
    return dict(drains=len(cuts),opportunities=len(issued),
        first=[sum(c["first"]==i for c in issued) for i in range(4)],
        delivery=sum(c["delivered_at_next"]>c["delivered_at_query"] for c in issued),
        delivery_by_first=[sum(c["delivered_at_next"]>c["delivered_at_query"]
                               for c in issued if c["first"]==i) for i in range(4)],
        no_delivery_between=sum(gaps),pairs=len(gaps),longest=longest,
        median_ns=median(waits),p95_ns=p95(waits),max_ns=max(waits))


def aggregate(rows):
    result=[]
    for r in rows:
        if r["kind"] not in (2,3) or r["post"] not in (0,4):
            continue
        a,b = r["jobs"]
        span = max(a["duration_ns"],b["duration_ns"])/1e6
        result.append(dict(kind=r["kind"],post=r["post"],both_ms=span,application_MiB_s=16000/span,
                           total_ms=r["wall_ms"],busy=r["busy"],fixed_bundle_MiB_s=16000/r["wall_ms"]))
    return result


def replay(samples):
    require(tuple(samples["columns"])==tuple(FIELDS) and samples["v8"]==base.sha(V8),"source")
    result=[]
    for boot in samples["boots"]:
        require(len(boot["rows"])==6,"phases")
        for row in boot["rows"]:
            require(len(row["intervals_ns"])==64 and p95(row["intervals_ns"])/1e6==row["p95_ms"],"rank")
            if row["probe"]:
                counter = actions(row["cuts"])
                if row.get("missing_submit"):
                    require(row["post"]==18 and row["suppressed"]>0,"suppression")
                    counter=dict(suppressed=row["suppressed"],missing_submit=row["missing_submit"])
                elif row["post"]==18:
                    require(counter["opportunities"]>0 and sum(counter["first"][1:])==0,"suppression")
            else:
                counter = None
            result.append(dict(series=boot["series"],order=boot["order"],post=row["post"],probe=row["probe"],
                               metrics=metrics(row),actions=counter))
    return dict(results=result,mix_v8={b["order"]:aggregate(b["rows"])
                for b in json.loads(V8.read_text())["boots"] if b["series"]=="mix"})


if __name__=="__main__":
    action,path=sys.argv[1:]
    require(action in ("collect","replay"),"command")
    data=(dict(columns=FIELDS,v8=base.sha(V8),boots=[collect(Path(path),n,o)
          for n in ("third","peer") for o in ORDERS]) if action=="collect"
          else replay(json.loads(Path(path).read_text())))
    print(json.dumps(data,sort_keys=True,indent=1))
