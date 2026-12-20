"""Audit paginated frozen MEM-T0 samples before computing any dwell statistic."""
from pathlib import Path
import sys,json

def decode(pages):
    header=None
    samples=[]
    for page in pages:
        h,*lines=page.splitlines()
        if h.split()[0]!="mem01" or header and h!=header:
            raise ValueError("mixed epochs")
        header=h
        epoch,stride,used,seen,lost,puts,ready,start,stop,left,right=map(int,h.split()[1:])
        if not (0<start<=stop and 0<stride and 0<=used<=256 and
                0<=lost and used+lost==(seen+stride-1)//stride and len(lines)==min(16,used-len(samples))):
            raise ValueError("invalid totals")
        for line in lines:
            generation,i,ts,ret,ok,state=map(int,line.split())
            if not (generation==epoch and start<=ts<=stop and 1<=i<=seen and (i-1)%stride==0
                    and (not samples or samples[-1][0]<i) and state in range(6)
                    and (ts<=ret<=stop if state in (1,2,3,4) else ret==0)
                    and (ret<=ok<=stop if state in (2,3) else ok==0)):
                raise ValueError("invalid sample")
            samples.append((i,ts,ret,ok,state))
    if (header is None or len(samples)!=used or sum(bool(r[2]) for r in samples)!=puts
            or sum(bool(r[3]) for r in samples)!=ready):
        raise ValueError("missing samples")
    return dict(generation=epoch,stride=stride,left=left,right=right,lost=lost,
                duration_ns=stop-start,seen=seen,put_ns=[r-t for _,t,r,_,_ in samples if r],
                recyclable_ns=[a-t for _,t,_,a,_ in samples if a],
                censored_ns=[stop-t for _,t,_,_,s in samples if s==0],
                refused=sum(s==4 for *_,s in samples),unobservable=sum(s==5 for *_,s in samples),
                incomplete=sum(s==1 for *_,s in samples))

def check():
    fixture="mem01 2 4 3 16 1 1 1 20 90 4 8\n2 1 22 49 51 3\n2 5 31 0 0 0\n2 13 40 0 0 5"
    r=decode([fixture])
    assert (r["censored_ns"],r["put_ns"],r["recyclable_ns"],r["unobservable"])==([59],[27],[29],1)
    for f in (fixture[:-15],fixture.replace("49","20"),fixture.replace("2 5","2 1")):
        try:
            decode([f])
        except ValueError:
            continue
        raise AssertionError("expected refusal")

if __name__=="__main__":
    check()
    if sys.argv[1:]:
        print(json.dumps(decode([Path(f).read_text() for f in sys.argv[1:]])))
