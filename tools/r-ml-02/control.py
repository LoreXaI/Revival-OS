"""Paired repetitions using the unchanged R-ML-01 binaries and reducer."""
from transfer import T,check
import matched_report as m
from block_report import receipt,dump
from pathlib import Path
import sys,json

def acquire(root):
    boots=[]
    for group in ("steady","light"):
        for order in ("start","return"):
            meta,text=receipt(root/(group+"-"+order))
            meta["points"]=[s.split() for s in text.splitlines() if s.split() and s.split()[0]
                in "POINT PLAN BEGIN EDGE B C RESULT READER GATES STATES YIELDS COUNTS".split()]
            boots.append(meta)
    return boots

def audit(boots):
    old=T.parents[1]/"wiki/docs/testing/evidence/r-ml-01/v1"
    original=json.loads((old/"matched_samples.json").read_text())
    check(len(boots)==4,"controls")
    for a,b in zip(original[-4:],boots,strict=True):
        check(a["name"]==b["name"] and a["inputs"]["kit"]==b["inputs"]["kit"]
              and a["inputs"]["boot"]==b["inputs"]["boot"],"identity")
    # Keep the fixed eight-session contract of the original reducer.
    def keep(v):
        return [r for r in v["rows"] if r["suite"] in ("light","steady")]
    return dict(previous=keep(m.report(original)),current=keep(m.report(original[:4]+boots)))

if __name__=="__main__":
    path=Path(sys.argv[1])/"replay.json"
    if len(sys.argv)>2:
        dump(path,acquire(Path(sys.argv[2])))
    dump(path.with_name("controls.json"),audit(json.loads(path.read_text())))
