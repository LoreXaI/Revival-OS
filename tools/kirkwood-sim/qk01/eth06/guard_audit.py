# SPDX-License-Identifier: GPL-3.0-or-later
"""ETH-06 retrospective falsification, not a calendar fit or a live observer."""
import argparse
import hashlib
import json
from pathlib import Path
from eth06.f0_health import contrast
from eth06.f0_ticks import reduce, require

Q = '8b4e77d28056c9d0a1c06e527c947f673c2d3f1dc91253f2e180c0171cb2a456'
B = 'e7f3e116b44c51896535faaf9a82b39e6687fb0dc1e4db350d79660d51f7181d'
REPLAY = '6e728c775efb7f2405d1d07352af97ed92b67c7e6ccb36cff99514684ae301bc'
TAIL = 'aafcf9880b48a569d0c8a1d1c182377bbc30dac8b67f11f091a0429368b66f87'
TICK = 10_000_000


def load(path, pin):
    raw = Path(path).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == pin)
    return json.loads(raw)


def tail_extract(replay):
    r = load(replay,REPLAY)
    require(r['hz'] == 100 and not r['fit_allowed'] and not r['exact_attribution'])
    tail = r['tail']
    return dict(replay_sha256=REPLAY, manifest_sha256=r['manifest_sha256'],
                system_ticks=tail['system_ticks'], exposure_nas_ns=tail['exposure_nas_ns'],
                observer_cpu_ns=tail['observer_cpu_ns'],
                separate={name:{k:sum(data[k]) for k in ('own_ticks','waited_ticks')}
                          for name,data in tail['roles'].items() if name in ('health','irq')},
                host_rpc={name:tail['host_rpc'][name] for name in ('health','irq')})


def quiet_interval(q):
    """Parallel evidence on two clocks. CPU observer is inside busy, not an addend."""
    nas_low,nas_high = q['exposure_nas_ns']
    require(0 < nas_low <= nas_high)
    out = {}
    for name in ('health','irq'):
        fields = q['separate'][name]
        rpc = q['host_rpc'][name]
        lower,upper = rpc['exposure_host_ns']
        short,long = rpc['pending_host_ns']
        require(0 < lower <= upper and 0 <= short <= long <= upper)
        credits = fields['waited_ticks']
        cpu = [max(0,credits-2)*TICK/nas_high, (credits+2)*TICK/nas_low]
        pending = [short/upper, min(1,long/lower)]
        out[name] = dict(leader_ticks=fields['own_ticks'], child_credit_ticks=credits,
                         child_credit_fraction=cpu, host_pending_fraction=pending,
                         complete=rpc['complete'], crossings=[rpc['cross_open'],rpc['cross_close']],
                         credit_above_pending=cpu[0]>pending[1], cost_per_call=None)
    ticks = q['system_ticks']
    return dict(busy_ticks=sum(ticks[k] for k in (0,1,2,5,6)), total_ticks=sum(ticks),
                snapshot_process_ns=q['observer_cpu_ns'], guards=out)


def outside(row, stress):
    """Five busy fields minus two worker fields. Denominator uses all eight fields."""
    total = sum(row[name] for name in ('busy','idle','iowait','steal'))
    require(total>8*stress and row['outside']==row['busy']-row['worker_user']-row['worker_system'])
    return [(row['outside']-7*stress)/(total+8*stress),
            (row['outside']+7*stress)/(total-8*stress)]


def bounds(low,high,delta):
    """Necessary condition for a common occupancy gain in [0,1]. No estimate."""
    require(low<=high)
    if delta==0:
        return [0,1] if low<=0<=high else None
    a,b=sorted((low/delta, high/delta))
    return [max(0,a),min(1,b)] if max(0,a)<=min(1,b) else None


def pair(ticks, rpc, stress):
    require(ticks['ids']==rpc['ids'])
    off,on = [outside(ticks[k],stress) for k in ('off','on')]
    low,high = on[0]-off[1], on[1]-off[0]
    x,y = [rpc[k]['get'] for k in ('off','on')]
    p,q = [r['health_ns']/r['exposure_ns'] for r in (x,y)]
    delta=q-p
    return dict(ids=rpc['ids'], on_first=ticks['on_first'], delta_outside=[low,high],
                pc_pending_off_on=[p,q], delta_pending=delta, unit_residual=[low-delta,high-delta],
                minimum_other_change=max(0,low-max(0,delta),min(0,delta)-high),
                feasible_gain=bounds(low,high,delta))


def audit(root,tail):
    root=Path(root)
    public = load(root/'quiet-v1/quiet.json',Q)
    main = public['quiet']
    edges = load(root/'quiet-v1/bounds.json',B)
    extra = load(tail,TAIL)
    require(public['source_manifest_sha256']==extra['manifest_sha256'] and
            public['system_ticks_hz']==100 and extra['replay_sha256']==REPLAY)
    primary=quiet_interval(dict(main, exposure_nas_ns=[main['interval_lower_ns'],main['interval_upper_ns']],
                                host_rpc=edges['host_rpc']))
    require(primary['busy_ticks']==edges['busy_ticks'])
    t=reduce(root)
    c=contrast(root)
    sessions={}
    for source, rows in t['sessions'].items():
        name='eth06-solo-diag-01' if len(rows)==4 else 'eth06-solo-accounting-01'
        sessions[name]={}
        for stress in (1,2):
            pairs=[pair(r,h,stress) for r,h in zip(rows,c['sessions'][name],strict=True)]
            possible=[p['feasible_gain'] for p in pairs]
            sessions[name][f'tick_x{stress}']=dict(pairs=pairs, shared_gain_possible=bool(
                all(possible) and max(v[0] for v in possible)<=min(v[1] for v in possible)))
    return dict(schema='eth06-guard-audit-v1', fit_allowed=False, timing_eligible=False, causal=False,
                quiet=dict(main=primary,tail=quiet_interval(extra)), sessions=sessions,
                interaction_estimate=None, transfer_cost=None)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('tail',nargs='?',type=Path)
    args=p.parse_args()
    output=audit(args.source,args.tail) if args.tail else tail_extract(args.source)
    print(json.dumps(output,indent=2,sort_keys=True))
