"""Offline diagnostic coincidence. Same host clock, time intervals are not CPU."""
from pathlib import Path
import hashlib
import json
import sys
from .f0_ticks import reduce, require

HEALTH = 'a7a65ce2a9d6a11b6e351499cae79152ee63ae1b3a57613969cee9475a8fdd2f'
S = 10**9


def overlap(spans, a, b):
    require(a < b and all(x < y for x,y in spans))
    require(all(x[1] <= y[0] for x,y in zip(spans,spans[1:])))
    return sum(max(0,min(y,b) - max(x,a)) for x,y in spans)


def measures(row):
    t = row['elapsed_ns']
    a,b = row['gap45_ns']
    spans = row['health_rpc_ns']
    require(0 < a < b <= t and spans[0][0] <= -4*S and spans[-1][1] >= t >= 5*S)
    cuts = {'pre4':(-4*S,0), 'first4':(0,4*S), 'first5':(0,5*S),
            'get':(0,t), 'gap45':(a,b)}
    return {k:dict(health_ns=overlap(spans,*v), exposure_ns=v[1]-v[0]) for k,v in cuts.items()}


def contrast(root):
    root = Path(root)
    ticks = reduce(root)
    data = (root/'health-v1/health.json').read_bytes()
    require(hashlib.sha256(data).hexdigest() == HEALTH)
    sessions = json.loads(data)['sessions']
    output = dict(health_sha256=HEALTH, fit_allowed=False, timing_eligible=False,
                  causal=False, sessions={})
    for path,pairs in ticks['sessions'].items():
        public = json.loads((root/path).read_bytes())
        sid = 'eth06-solo-diag-01' if len(pairs)==4 else 'eth06-solo-accounting-01'
        sample = sessions[sid]
        require(sample['manifest_sha256'] == public.get('source_manifest_sha256',public.get('manifest_sha256')))
        rows = sample['rows']
        require(len(rows) == len(public['rows']) == len(pairs)*2)
        for r,v in zip(rows,public['rows']):
            require(r['id'] == v['id'] and r['elapsed_ns'] == v.get('GET_ns',v.get('elapsed_ns')))
            require(r['dashboard'] == v.get('dashboard',v.get('dashboard_on')))
            if 'sink' in v:
                require(r['gap45_ns']==v['sink'][3:5])
        summary = []
        for j,p in enumerate(pairs):
            arm = rows[j*2:j*2+2]
            require(p['ids'] == [x['id'] for x in arm])
            off,on = [measures(x) for x in sorted(arm,key=lambda r:r['dashboard'])]
            diff = {k:on[k]['health_ns']-off[k]['health_ns'] for k in off}
            ext = p['on_minus_off']['outside']
            summary.append(dict(ids=p['ids'], off=off,on=on,outside_delta_ticks=ext,
                                health_delta_ns=diff,
                                same_nonzero_sign={k:v*ext>0 for k,v in diff.items()}))
        output['sessions'][sid] = summary
    return output


if __name__ == '__main__':
    print(json.dumps(contrast(sys.argv[1]), indent=2, sort_keys=True))
