#!/usr/bin/env python3
"""Compare disk aggregation in existing REF observations, never interpolate."""
import json
from pathlib import Path
import observed
import setup_cost
from aggregation import interval, need

HERE = Path(__file__).resolve().parents[2]/'wiki/docs/testing/evidence/raid1-opt-01/v9'


def edge(r):
    return dict(t=r['uptime'],end=r['uptime_end'],done_KiB=r['done_kib'],
                irq=r['irq']['storage'],stat=r['members'])


def report(base=HERE):
    prep=json.loads((base/'setup.json').read_bytes())['data']
    obs=json.loads((base/'observed.json').read_bytes())['data']
    setup_cost.reduce(prep)
    observed.reduce(obs)
    a,b=map(edge,prep['preparation'])
    c,d,e=[edge(obs['edges'][k]) for k in ('before','client-before','client-after')]
    lo=max(a['done_KiB'],c['done_KiB'])
    hi=min(b['done_KiB'],d['done_KiB'])
    solo=[edge(f) for f in prep['solo'] if lo<=f['done_kib']<=hi]
    need(len(solo)>=3, 'no complete isolated interval inside both setups')
    nested=interval(solo[0],solo[-1])
    # Even attributing ALL events from each wider interval to its interior
    # cannot exceed these counts. Denominator is logical progress, not sectors.
    bounds={}
    for tag,outer in [('04',interval(a,b)),('05',interval(c,d))]:
        bounds[tag]={key+'_per_MiB':outer[key]/nested['dose_MiB']
                     for key in ('reads','irq')}
        bounds[tag]['member_reads_per_MiB']=[m['reads']/nested['dose_MiB']
                                              for m in outer['members']]
    return dict(setup_04=interval(a,b),setup_05=interval(c,d),
                enclosing_05=interval(d,e), nested_solo=nested, upper_bounds=bounds,
                without_last_interval=interval(solo[0],solo[-2]),
                common_progress_KiB=[lo,hi],timing_eligible=False)


if __name__=='__main__':
    print(json.dumps(report(),sort_keys=True,indent=2))
