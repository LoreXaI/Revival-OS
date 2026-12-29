"""Audit successful and excluded disposable probes separately."""
import sys,json,re
from pathlib import Path
from block_report import receipt,_digest,check,SPECS

def evaluate(path):
    spec,mode=path.name.rsplit("-",1)
    unit=int(spec.split("-")[0])
    if not (path/"end.json").is_file():
        return dict(name=path.name,admitted=False,
                    sha256={k.name:_digest(k.read_bytes()) for k in path.iterdir() if k.is_file()})
    meta,t=receipt(path)
    meta["admitted"]=True
    markers=("ONE ","MISMATCH ","FUNCTIONAL-PASS","CANCEL-RESUMED","RECOVERY-VERIFIED",
        "FAULT-","BBIN","BBOUT","BBAGAIN ","BBCHECK","CROSS ","ENDREGION ")
    meta["result"]=[l.rstrip() for l in t.splitlines() if l.startswith(markers) or
        "bitmap:" in l or "I/O error, dev sd" in l]
    if mode=="functional":
        for op in ("check","repair"):
            for slot,sectors in [(0,2*unit),(1019,130944%(unit*2) or 2*unit)]:
                check(f"ONE {slot} {op} {sectors}" in meta["result"],"mismatch count")
            check("MISMATCH "+op+" 512" in meta["result"],"historical mismatch")
        for r in ("RECOVERY-VERIFIED","CANCEL-RESUMED","FUNCTIONAL-PASS"):
            check(r in meta["result"],r)
    if mode.startswith("fault"):
        check("FAULT-CLEAN "+("sdb" if mode=="fault0" else "sdc") in meta["result"],"fault")
    if mode=="bitmap":
        check("bitmap:" in t,"missing bitmap")
    if mode=="badblock":
        for tag in ("BBIN","BBOUT","BBAGAIN"):
            check(tag+" 136 8" in meta["result"],tag)
        check(any(line.startswith("BBCHECK 0 258 ") for line in meta["result"]),"bad range")
    if mode=="boundary":
        for tag,n,last in [("CROSS",2,131072),("ENDREGION",257,261632)]:
            row,=[r.split() for r in meta["result"] if r.startswith(tag+" ")]
            check([int(row[i]) for i in (1,4,5,6,7)]==[n,130944,last,0,391],tag)
    return meta

def stack(tree):
    by_spec={}
    for s in SPECS:
        path=tree/(s+".su")
        by_spec[s]=dict(raw_sha256=_digest(path.read_bytes()),
             frames=[line for line in path.read_text().splitlines() if any(
             x in line for x in (":process_checks",":raid1d",":sync_request_write",":raid1_sync_request"))])
    return by_spec

if __name__=="__main__":
    print(json.dumps(dict(stack=stack(Path(sys.argv[1])),runs=[evaluate(f) for d in sys.argv[2:]
        for f in sorted(Path(d).iterdir()) if f.is_dir() and f.name.rsplit("-",1)[1] not in ("start","return")]),
        indent=2,sort_keys=True))
