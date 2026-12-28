# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-index recurrence under an exchangeable placement of threshold runs."""
from collections import Counter
from functools import lru_cache
from math import comb
from hashlib import sha256
from itertools import accumulate, pairwise
from random import Random
import json
from .transfer import PUBLIC, PRIOR, read


def runs(gaps, threshold):
    """Pairs (run length, zero-based position of first maximum), peaks 1-based."""
    if len(gaps) != 49 or not all(type(x) is int and x >= 0 for x in gaps):
        raise ValueError("49 complete READs required")
    shapes, peaks = [], []
    i = 0
    while i < len(gaps):
        if gaps[i] < threshold:
            i += 1
            continue
        j = i + 1
        while j < len(gaps) and gaps[j] >= threshold:
            j += 1
        pos = max(range(i,j), key=gaps.__getitem__)
        shapes.append((j-i, pos-i))
        peaks.append(pos+1)
        i = j
    return shapes, peaks


def place(shapes, rng):
    # Compress each run to a marker, and remove one mandatory internal zero.
    # Choose marker positions uniformly. Undo both transformations when decoding.
    order = rng.sample(shapes,len(shapes))
    places = sorted(rng.sample(range(50-sum(n for n,_ in shapes)),len(shapes)))
    offset = 1
    peaks = []
    for pos,(length,delta) in zip(places,order,strict=True):
        peaks.append(pos+offset+delta)
        offset += length
    return peaks


def score(peaks, period):
    return max(Counter(i % period for i in peaks).values(), default=0)


def equal_runs_tail(shapes, period, minimum):
    """Exact sensitivity for identical runs and a strict phase majority.

    Each placement has at most one majority phase. Count disjoint successes
    over compressed positions, then normalize by all legal placements.
    """
    n = len(shapes)
    if not n or len(set(shapes)) != 1 or minimum*2 <= n:
        return None
    size, delta = shapes[0]
    slots = 50-size*n

    @lru_cache(None)
    def ways(pos, k, need, phase):
        if not need:
            return comb(slots-pos,n-k)
        if slots-pos < n-k or need > n-k:
            return 0
        hit = (pos+size*k+delta+1) % period == phase
        return ways(pos+1,k,need,phase)+ways(pos+1,k+1,need-hit,phase)

    return sum(ways(0,0,minimum,p) for p in range(period))/comb(slots,n)


def analyze(gaps, cfg, family):
    result = []
    times = list(accumulate(gaps))
    for threshold in cfg["thresholds_ms"]:
        shapes, peaks = runs(gaps, threshold*10**6)
        period = cfg["period"]
        cell = dict(threshold_ms=threshold, peaks=peaks, shapes=shapes,
                    delta_ns=[times[y-1]-times[x-1] for x,y in pairwise(peaks)],
                    exact_steps=sum(y-x==period for x,y in pairwise(peaks)),
                    same_phase=score(peaks, period), tests=[])
        if len(peaks) >= cfg["min_peaks"]:
            rng = Random(cfg["seed"])
            scores = {p:score(peaks,p) for p in cfg["control_periods"]}
            hits = dict.fromkeys(scores,0)
            for _ in range(cfg["draws"]):
                sample = place(shapes, rng)
                for p in scores:
                    hits[p] += score(sample,p) >= scores[p]
            for p in scores:
                prob = (hits[p]+1)/(cfg["draws"]+1)
                exact = equal_runs_tail(shapes,p,scores[p])
                cell["tests"].append(dict(period=p, max_count=scores[p], p=prob,
                                          exact=exact, exact_adjusted=None if exact is None else min(1.,exact*family),
                                          bonferroni=min(1.,prob*family)))
        result.append(cell)
    return result


def sources():
    base = PUBLIC.parents[1]
    for name in ("sim07/v1/sim07-arm926-b04","sim07/v2/sim07b-arm926-b05",
                 "eth06/live-92-v1/physical","eth06/physical-94-v1/extras",
                 "eth06/physical-94-v1/igb","eth06/close-95-v1/observed"):
        path = base/(name+".json")
        pin = sha256(path.read_bytes()).hexdigest()
        data = json.loads(path.read_bytes())
        if name.startswith("sim07"):
            for r in data["windows"]:
                if r["depth"] == r["read_MiB"] == 1:
                    yield name,pin,str(r["index"]),r["delivery_gaps_ns"]
        elif name.endswith("/observed"):
            for r in data["rows"]:
                if r["admitted"] and r["spec"]["workload"]=="smb":
                    yield name,pin,str(r["spec"]["position"]),r["detail"]["smb_gaps_ns"]
        else:
            for r in data.get("rows", data.get("windows",data.get("admitted"))):
                if r["peak_reads"]==1 and r["cap_B"]==1048576:
                    edges = [0]+r["delivery_ns"]
                    yield name,pin,r["id"],[b-a for a,b in pairwise(edges)]


def replay():
    cfg = read(PUBLIC/"prior.json", PRIOR)["gaps"]
    inputs = list(sources())
    family = len(inputs)*len(cfg["thresholds_ms"])*len(cfg["control_periods"])
    return dict(schema="phy01-recurrence-1", historical=True, fit_allowed=False,
                prior=PRIOR, family=family, windows=[
        dict(source=src,sha256=pin,slot=slot,tests=analyze(gaps,cfg,family))
        for src,pin,slot,gaps in inputs])


if __name__=="__main__":
    print(json.dumps(replay(), sort_keys=True, indent=2))
