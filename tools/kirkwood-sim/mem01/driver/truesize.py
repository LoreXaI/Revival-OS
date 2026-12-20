"""Initial, pre-GRO accounting. Not a socket-buffer or TCP predictor."""
import argparse
from fractions import Fraction
import json
from pathlib import Path


def charge(layout):
    line = layout["line"]
    align = lambda n: ((n+line-1)//line)*line
    shinfo = align(layout["shared"])
    header = align(layout["skb"])
    assert layout["page"] == layout["head"]+shinfo == 4096
    assert layout["true0"] == shinfo+header
    assert layout["pad"] == line == 32 and layout["ip"] == 2
    head = align(layout["pad"]+1500+36)
    return dict(R0=head+layout["true0"],R1=head+layout["true0"],
                R2=layout["page"]+header,R3_copy=1024+header,
                split_hypothesis=2048+header)


def evaluate(layout):
    c = charge(layout)
    threshold = Fraction(c["R2"]-c["R0"], c["R2"]-c["R3_copy"])
    limits = {f"{k}_KiB":{v:k*1024//n for v,n in c.items()} for k in (64,256,512)}
    # Unknown residence time varies by frame type. Weight by buffer-time,
    # solving (1-s) * (R2-R0) <= s * relative_life * (R0-R3_copy).
    cuts = {}
    for ratio in (Fraction(1,10),Fraction(1,2),1,2,10):
        delta = c["R2"]-c["R0"]
        cuts[str(ratio)] = float(delta/(delta+ratio*(c["R0"]-c["R3_copy"])))
    # Same frame mix. These are potential incompatibilities between consecutive
    # candidates if all enter the same merge path. They are NOT lost merges.
    seq = {"grouped":[True]*32+[False]*32,"alternating":[True,False]*32}
    incompatible = {k:sum(x!=y for x,y in zip(v,v[1:])) for k,v in seq.items()}
    return dict(kind="analytical",unit="B",truesize=c,idealized_slots=limits,
                minimum_copy_fraction=str(threshold),minimum_by_small_to_large_lifetime=cuts,
                pp_recycle_changes_in_63_pairs=incompatible)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("layout",type=Path)
    p=cli.parse_args()
    print(json.dumps(evaluate(json.loads(p.layout.read_bytes())),sort_keys=True,indent=2))
