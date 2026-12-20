"""When can a larger return queue ask the allocator for more pages?"""
from .pages import simulate
from hashlib import sha256
from pathlib import Path
import json

POINTS=(16,24,30,31,32,33,40,45,46,47,48,63,64,78,79,80,96,128)


def episode(a,b,k):
    pkt = (1500,0,False,False)
    r = simulate([(1,[pkt]*a),(1000001,[pkt]*b)],"R2",k)
    assert r["drained"] and not r["max_deficit"]
    c = r["counts"]
    assert c["packets"] == a+b and c["publish"]==a+b and not c["drops"]
    return dict(capacity=k,full=c["ring_full"],allocated=c["pages"],
                hits=c["reused"],mapping=c["map"],rest_pages=r["rest_pages"],
                rest_cache=r["rest_cache"],peak_bytes=r["peak_bytes"])


def report():
    tests=[]
    for a,b in ((1,31),(15,31),(16,31),(15,64),(16,64)):
        rows=[episode(a,b,k) for k in POINTS]
        tests.append(dict(first=a,second=b,rows=rows))
    return dict(synthetic=True,episodes=len(tests)*len(POINTS),traces=len(tests),
                engine_sha256=sha256(Path(__file__).with_name("pages.py").read_bytes()).hexdigest(),
                comparisons=tests)


if __name__=="__main__":
    print(json.dumps(report(),sort_keys=True,indent=2))
