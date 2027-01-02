"""NFS-READ-01. Use only mount payload bytes, never RPC headers."""
from pathlib import Path
import json

def score(r):
    t = r['delivery_ns']
    assert len(t) == 264
    steps = [b - a for a, b in zip(t, t[1:])]
    assert min(steps) > 0
    read = r['read']
    rpc = read['operations']
    elapsed = r["elapsed_ns"]
    return dict(test=r['test'], calls=264*1024//r['request_KiB'],
                MiB_s=264e9/elapsed, sustained_MiB_s=263e9/(t[-1]-t[0]),
                after16_MiB_s=248e9/(t[-1]-t[15]), READ=rpc, payload_KiB=r['client_B']/1024/rpc if rpc else None,
                excess_KiB=(r['client_B']-264*2**20)/1024,
                concurrency=read['response_ms']*1e6/elapsed,
                first_ms=t[0]/1e6, p99_ms=sorted(steps)[260]/1e6,
                max_ms=max(steps)/1e6, max_MiB=steps.index(max(steps))+2,
                stalls=[(i, v/1e6) for i,v in enumerate([t[0]]+steps,1) if v>=350000000],
                retrans=read['extra_transmissions'], errors=read.get('errors'),
                verified=r['verified'])

if __name__ == '__main__':
    rows=json.loads(Path(__file__).with_name('nfs.json').read_text())
    for row in rows:
        print(json.dumps({k:round(v,3) if isinstance(v,float) else v for k,v in score(row).items()}))
