"""Look for copy/loan counterexamples beyond the initial fixed phase and pin cost."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

from pressure import MODES, PAGE, RAM, run, compare
from replay import arbiter, check

PRIMARY = "81b8e39ba6d39dae2ff0d0aaa275408efbcf2a4cb81335685bc8e3ed4e3f54d4"
PIN = (500,8000,16000)
LIFE = (100000,500000,1000000,2000000,5000000,10000000,20000000)


def trial(bus):
    for profile,phase,reverse,pin,rx in product(("low","high"),(40000,200000),(0,1),PIN,(0,64)):
        for hold in LIFE:
            arms = {mode:run(bus,profile,hold,100,0,rx,32,mode,pin=pin,phase=phase,reverse=reverse)
                    for mode in MODES}
            check(all(r["status"]=="completed" for r in arms.values()),"unexpected infeasibility")
            yield dict(profile=profile,phase_ns=phase,fragmented_first=bool(reverse),
                       pin_ns=pin,budget=RAM-rx,hold_ns=hold,arms=arms)


def summarize(rows):
    by_pin = {}
    example = {}
    crossover = {}
    for pin in PIN:
        subset = [r for r in rows if r["pin_ns"]==pin]
        x = [[r["arms"][k] for r in subset] for k in ("copy","aligned")]
        by_pin[pin] = compare(*x)
    last = None
    for row in rows:
        a,b,c = (row["arms"][k] for k in MODES)
        d = b["peak_pages"]-a["peak_pages"]
        if row["hold_ns"]==LIFE[0]:
            last = None
        if d<0:
            last = [row["hold_ns"],d]
        if d>0 and last and not crossover:
            crossover = {k:v for k,v in row.items() if k not in ("arms","hold_ns")}
            crossover.update(lower=last, higher=[row["hold_ns"],d])
        if c["cpu_ns"]>a["cpu_ns"] and not example:
            example = {k:v for k,v in row.items() if k!="arms"}
            example.update(copy_ns=a["cpu_ns"],aligned_ns=c["cpu_ns"])
    return dict(by_pin=by_pin,first_cpu_regression=example,first_peak_crossing=crossover)


def snapshots():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from model import pages
    def load(variant,capacity,trace):
        q = pages.simulate(trace,variant,capacity,horizon_ns=1000000,audit=True)
        check(q["drained"] and not q["counts"]["drops"] and q["end_ring"]==128,
              "unusable accounting state")
        return q
    def margin(ref,item,field):
        delta = item[field]-ref[field]
        pages_needed = (delta+PAGE-1)//PAGE
        return [delta,pages_needed,RAM-pages_needed-64,RAM-pages_needed-16]
    table = []
    for size in (0,64,1500):
        batch = [(1000000,[(size,5000000,True,False)]*64)] if size else []
        ref = load("R0",0,batch)
        for variant,capacity in product(("R2","R3"),(8,32,128,512)):
            item = load(variant,capacity,batch)
            table.append(dict(payload=size,mode=variant,capacity=capacity,
                end=margin(ref,item,"end_bytes"),rest=margin(ref,item,"rest_bytes")))
    return dict(source=sha256(Path(pages.__file__).read_bytes()).hexdigest(),
                columns=["delta_B","ceil_pages","private_limit_128K_pages","private_limit_32K_pages"],
                rows=table)


if __name__=="__main__":
    folder = Path(sys.argv[2])
    check(sha256((folder/"pressure.csv").read_bytes()).hexdigest()==PRIMARY,"historical grid changed")
    material = list(trial(arbiter(sys.argv[1])))
    summary = summarize(material)
    raw = folder/"extension.jsonl"
    raw.write_text("".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in material))
    result = dict(kind="synthetic",groups=len(material),runs=len(material)*3,
                  sha256=sha256(raw.read_bytes()).hexdigest(),
                  generator=sha256(Path(__file__).read_bytes()).hexdigest(),
                  primary=PRIMARY,**summary)
    (folder/"extension.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    (folder/"margins.json").write_text(json.dumps(snapshots(),sort_keys=True,indent=2)+"\n")
