"""Learn an evaluation order, preserving all 32 answers, including unseen x."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import sys
import learn


def compile_tree(mask, support):
    @lru_cache(None)
    def visit(states):
        actions={(mask>>x)&1 for x in states}
        if len(actions)==1:
            return 0,0,actions.pop()
        options=[]
        for bit in (1,2,4,8,16):
            halves=[tuple(x for x in states if bool(x&bit)==v) for v in (False,True)]
            if not all(halves):
                continue
            left,right=map(visit,halves)
            n=sum(support[x] for x in states)
            options.append((n+left[0]+right[0],1+left[1]+right[1],
                            [bit,left[2],right[2]]))
        return min(options,key=lambda y:y[:2])
    return visit(tuple(range(32)))[2]


def execute(tree,x):
    seen=[]
    while isinstance(tree,list):
        bit,no,yes=tree
        seen.append(bit)
        tree=yes if x&bit else no
    return tree,seen


def count(mask,tree,states):
    visits=Counter()
    for x in range(32):
        action,path=execute(tree,x)
        if action!=mask>>x&1 or len(path)!=len(set(path)):
            raise ValueError("policy mismatch")
        for bit in path:
            visits[bit]+=states[x]
    return dict(n=sum(states.values()),visits=dict(visits),tests=sum(visits.values()))


def discovery(boots):
    """Derive a veto on common training support, never consult held-out cases."""
    train=[]
    geometry=[]
    for b in boots:
        if b["start"]["tag"]!="C4":
            continue
        if b["size"]==130944:
            train.append({v&31 for c in b["cells"] if c["params"][-1]==learn.R
                          for v in c["STATES"][0]})
        if b["size"]==524160:
            geometry.append(Counter(v&31 for c in b["cells"] for v in c["STATES"][0]))
    common=set.intersection(*train)
    observed=set.union(*(set(h) for h in geometry))
    supported=sum(1<<x for x in common)
    veto=learn.R & ~0x55555555 & supported
    conservative=learn.R & ~veto
    checks=[]
    for x in range(32):
        p,i,o,d,w=[bool(x&bit) for bit in (1,2,4,8,16)]
        checks.append(bool(conservative>>x&1)==(not p or o or (i and not d)))
    if not all(checks):
        raise ValueError("unverified fallback")
    signatures={}
    for m in learn.rules():
        signatures[m]=[sum(n for v,n in h.items() if m>>v&1) for h in geometry]
    matches={}
    for name,predicate in {
            "only_pending_no_progress":lambda x:x&3==2,
            "fallback":lambda x:conservative>>x&1,
            "prioritize_quiet":lambda x:x==0}.items():
        matches[name]=[sum(n for v,n in h.items() if predicate(v)) for h in geometry]
    return dict(train_R_common=sorted(common),veto=sorted(x for x in range(32) if veto>>x&1),
                conservative_mask=conservative,states_checked=len(checks),
                geometry_support=sorted(observed),manual_and_synth=signatures,
                retrospective_counts=matches)


def evaluate(boots):
    by_fold={}
    gaps={}
    for b in boots:
        size=(b["size"]+128)//2048
        if b["start"]["tag"]!="C4":
            continue
        for c in b["cells"]:
            m=c["params"][-1]
            states=c["STATES"][0]
            by_fold.setdefault(size,{}).setdefault(m,Counter()).update(x&31 for x in states)
            if size!=256:
                continue
            for i,x in enumerate(states):
                kind="empty" if x&31==0 else "inflight" if x&2 else None
                if kind:
                    key="end" if i+1==len(states) else "near" if (states[i+1]>>5)-(x>>5)<=4 else "far"
                    gaps.setdefault(kind,{}).setdefault(m,Counter())[key]+=1
                    if key!="end":
                        delta=(states[i+1]>>5)-(x>>5)
                        gaps[kind][m]["blocks_"+str(delta)]+=1
    trees={}
    for m in learn.rules():
        tree=compile_tree(m,by_fold[64][m])
        trees[m]=dict(tree=tree,panels={s:count(m,tree,rows[m]) for s,rows in by_fold.items() if m in rows})
    return dict(trees=trees,gaps=gaps,discovery=discovery(boots))


if __name__=="__main__":
    print(json.dumps(evaluate(json.loads(Path(sys.argv[1]).read_text())),sort_keys=True,indent=2))
