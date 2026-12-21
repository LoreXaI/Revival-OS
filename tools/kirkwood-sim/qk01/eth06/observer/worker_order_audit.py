"""One-sided conditional randomization audit of a balanced stock/direct block."""
from hashlib import sha256
from itertools import combinations, combinations_with_replacement
from collections import Counter
import json
from pathlib import Path
import sys


def load(root):
    check = (root / "SHA256SUMS.txt").read_bytes()
    assert sha256(check).hexdigest() == "4aaed3f74457a295ca17970400a70b3250e0a3b22cec3bcf998930ed7dac7003"
    for line in check.decode().splitlines():
        digest, name = line.split()
        assert sha256((root / name).read_bytes()).hexdigest() == digest
    w = json.loads((root / 'worker.json').read_bytes())
    assert w["original_decision"] == "suspended"
    rows = json.loads((root / 'components.json').read_bytes())
    assert [r["id"] for r in rows] == [
        f"sys01-e08-standby-app-v2-off-aa-{i:02}-{j}" for i in range(1,7) for j in (1,2)]
    t = [r["worker_ticks"]["user"] + r["worker_ticks"]["system"] for r in rows]
    d = tuple(a-b for a,b in zip(t[::2],t[1::2]))
    assert [-10*i for i in d] == w["costs"]["worker"]["delta_ms"]
    return d


def orders(n):
    return [tuple(1 if i in subset else -1 for i in range(n))
            for subset in combinations(range(n), n//2)]


def numerator(diff, order, pool):
    # Keeping outcomes fixed under the sharp null, each switch between
    # two allocations reverses the sign of a subset of paired contrasts.
    return sum(sum(x*y for x,y,z in zip(diff,order,other) if y != z) <= 0
               for other in pool)


def audit(d, pool, effects):
    # Under synthetic uniform saving h per direct GET, the score for
    # orientation v at fixed observed allocation z is v.d + h * v.z.
    # Gap from z's score is a multiple of h plus the null gap.
    n = len(d)
    base = [sum(x*y for x,y in zip(d,z)) for z in pool]
    ranks = {h:[] for h in effects}
    for i,z in enumerate(pool):
        margin = [(base[i]-b, 2*sum(x!=y for x,y in zip(z,v)))
                  for v,b in zip(pool,base)]
        for h in effects:
            ranks[h].append(sum(a+b*h <= 0 for a,b in margin))
    return ranks


def review(d):
    result = {"source":"worker-aa-v1","historical_first_minus_second_ticks":d,
              "tick_ms":10,"observed_pairs":6,"adhoc_fit":False,
              "original_app_v2":"suspended","sensitivity_only":True}
    effects = list(range(11))
    for n in (6,8):
        pool = orders(n)
        m = len(pool)
        assert m == {6:20,8:70}[n]
        # An order-specific extra tick to the second period only after
        # direct makes the maximum unique, even without any direct effect.
        for z in pool:
            assert numerator([0]*n,z,pool)==m
            assert numerator([1]*n,z,pool)==m
            assert numerator([-int(i==-1) for i in z],z,pool)==1
            assert numerator([1-2*int(i==-1) for i in z],z,pool)==1
        series = {h:[] for h in effects}
        extra = [()] if n == 6 else combinations_with_replacement(range(-9,10),2)
        for tail in extra:
            x = d+tail
            ranks = audit(x,pool,effects)
            if not tail or tail in ((-9,-9),(0,0),(-9,9)):
                for h,rr in ranks.items():
                    assert rr == [numerator([a+h*b for a,b in zip(x,z)],z,pool) for z in pool]
            for h,rr in ranks.items():
                series[h].append(sum(r*20<=m for r in rr))
        assert max(series[0]) <= m//20
        result[str(n)] = dict(
            allocations=m,alpha_numerator=m//20,alpha_denominator=m,
            carryover_only_example_numerator=1,flat_example_numerator=m,
            deterministic_extra_pairs=n-6, extra_patterns=len(series[0]),
            equal_order_in_each_half=sum(sum(z[:n//2])==0 for z in pool),
            balanced_sign_switches=dict(sorted(Counter(sum(x!=y for x,y in zip(z,z[1:]))
                                         for z in pool).items())),
            rejection_count_by_synthetic_saving_ms={
                10*h:dict(min=min(v),max=max(v)) for h,v in series.items()})
    return result


if __name__ == "__main__":
    print(json.dumps(review(load(Path(sys.argv[1]))),indent=2,sort_keys=True))
