"""One long-lived packet per receive burst can pin an entire order-3 allocation."""
from .pages import simulate
from hashlib import sha256
from pathlib import Path
import json

CASES = (
    ("order3","R0",0,3),
    ("order0","R0",0,0),
    ("pool128","R2",128,3),
    ("copy128","R3",128,3),
)


def scenario(mode):
    # Identical total volume. Both delayed cases keep precisely 34 out of
    # 578 packets for 50 ms, changing only which packets stay in the stack.
    batches = []
    for i in range(34):
        frames = []
        for j in range(17):
            hold = 50_000_000 if ((mode=="spread" and j==0) or
                                 (mode=="cluster" and i<2)) else 0
            frames.append((64,hold,True,False))
        batches.append((i*500000,frames))
    return batches


def run():
    data = {}
    for mode in ("none","cluster","spread"):
        rows = data[mode] = {}
        for label,v,c,order in CASES:
            result = simulate(scenario(mode),v,c,order=order,horizon_ns=17000000)
            row = {k:result[k] for k in ("peak_pages","peak_bytes","end_held","end_pages",
                                         "rest_pages","rest_bytes","peak_mapped")}
            row.update({k:result["counts"][k] for k in ("packets","map","alloc","copies")})
            if row["packets"]!=578 or row["end_held"]!=(0 if mode=="none" else 34):
                raise ValueError("unmatched volume")
            rows[label] = row
    return dict(traces=len(data),episodes=len(data)*len(CASES),synthetic=True,data=data,
                engine_sha256=sha256(Path(__file__).with_name("pages.py").read_bytes()).hexdigest())


if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True,indent=2))
