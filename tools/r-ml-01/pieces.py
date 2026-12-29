"""Finite oracle for a transport BIO containing at most four 64 KiB pieces.

Inputs are *after* subrange resolution. Do not copy a failed parent's status
to every child. We model decisions, not I/O, locks or member failure handling.
"""
import json
from itertools import product
from collections import Counter


def piece(state, size, repair):
    # Two members, A first, B second. No bad ranges or bitmap filtering.
    if state=="xx":
        return (0,None,True)
    if state=="xxsame":
        raise ValueError("unresolved")
    if state=="eq":
        return (0,None,False)
    if state=="ne":
        return (size,"B" if repair else None,False)
    if state in ("xA","xB"):
        return (size,state[1],False)
    raise ValueError(state)


def evaluate(states, tail, repair):
    if not 1<=tail<=128 or not 1<=len(states)<=4:
        raise ValueError("range")
    return [piece(s,tail if i==len(states)-1 else 128,repair)
            for i,s in enumerate(states)]


def report():
    totals=Counter()
    for n,tail,repair in product(range(1,5),(1,7,8,127,128),(False,True)):
        for states in product(("eq","ne","xA","xB","xx"),repeat=n):
            actions=evaluate(states,tail,repair)
            totals["cases"]+=1
            if "xx" in states:
                totals["no_source"]+=1
                continue
            if "xA" in states and "xB" in states:
                totals["two_aggregate_failures_but_recoverable"]+=1
            if set(states)<={"eq","ne"}:
                logical=sum(a[0] for a in actions)
                gross=(128*(n-1)+tail) if "ne" in states else 0
                totals["readable"]+=1
                totals["different_mismatch_count"]+=logical!=gross
                totals["extra_repair_sectors"]+=(gross-logical)*repair
    return dict(counts=totals,unit="sectors of 512 bytes",examples=[
        dict(events=e,check=evaluate(e,128,False),repair=evaluate(e,128,True))
        for e in [["eq","ne","eq","eq"],["xA","xB","eq","eq"],["xx","eq","eq","eq"]]])


if __name__=="__main__":
    print(json.dumps(report(),sort_keys=True,indent=2))
