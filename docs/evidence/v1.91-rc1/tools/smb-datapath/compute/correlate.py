#!/usr/bin/env python3
"""Offline check of the mixed H timing fixture. Emits relative time and aggregates only."""
import csv
import json
from pathlib import Path
import sys
from reduce import check, series

NS = 10**9
MIB = 2**20

def lines(path):
    return [json.loads(row) for row in path.read_text().splitlines()]

def analyse(root):
    phase, = lines(root / 'phases.jsonl')
    check(phase['status']=='observed' and phase['name']=='H', 'expected a completed H run')
    origin = round(phase['start']*NS)
    end = round(phase['end']*NS)
    clocks = json.loads((root / 'clocks-ns.json').read_text())
    check(len(clocks)==2 and all(rtt>0 for rtt,off in clocks), 'missing clock probes')
    # Hull, not intersection, to allow for offset changes. Add 1 us for NAS truncation.
    lo = min(off-(rtt+1)//2 for rtt,off in clocks)-1000
    hi = max(off+(rtt+1)//2 for rtt,off in clocks)+1000

    def relative(t):
        return [(t+offset-origin)/NS for offset in (lo,hi)]

    snapshots = lines(root / 'workers.jsonl')
    summary = series(snapshots)
    check(summary['samples']==26 and not summary['missed'] and not summary['unstable'], 'partial sample series')
    def key(g):
        return g['pid'],g['start']
    ident = set(map(key,snapshots[0]['groups']))
    check(all(set(map(key,row['groups']))==ident for row in snapshots), 'group membership changed')
    group = {k:[next(g for g in r['groups'] if key(g)==k) for r in snapshots] for k in ident}
    active, = [v for v in group.values() if (v[-1]['ut']+v[-1]['st'])>(v[0]['ut']+v[0]['st'])]
    check(all(g['ppid']==snapshots[0]['master'] for g in active), 'active member is not a direct child')

    with (root/'read.csv').open() as f:
        reads=list(csv.DictReader(f))
    received = [int(r['start_ns']) for r in reads if r['event']=='recv' and r['status']=='0']
    sizes = {int(r['result']) for r in reads if r['event']=='recv' and r['status']=='0'}
    size, = sizes
    check(len(received)==4 and size==8*MIB and phase['smb_bytes']==4*size, 'unexpected client fixture')
    with (root/'aead.csv').open() as f:
        aead = [tuple(map(int,r)) for r in csv.reader(f)]
    bulk = [r for r in aead if r[3]==size+80]
    check(len(bulk)==6 and all(0<=c<=b-a and iov==3 and rc==0 for a,b,c,n,iov,rc in bulk), 'unexpected bulk records')
    check(all(x[1]<=y[0] for x,y in zip(bulk,bulk[1:])), 'overlapping bulk records')

    calls=[]
    for a,b,c,n,iov,rc in bulk:
        inside = [i for i,r in enumerate(snapshots) if a<=r['begin_ns'] and r['end_ns']<=b]
        segment={}
        if len(inside)>=2:
            u,v=inside[0],inside[-1]
            segment=dict(span_s=(snapshots[v]['begin_ns']-snapshots[u]['begin_ns'])/NS,
                         **{k:active[v][k]-active[u][k] for k in ('ut','st','minflt','majflt','voluntary_ctxt_switches','nonvoluntary_ctxt_switches')})
        calls.append(dict(start_client_relative_s=relative(a),end_client_relative_s=relative(b),
                          wholly_inside_client=a+lo>=origin and b+hi<=end,ends_after_client=b+lo>end,
                          elapsed_s=(b-a)/NS, thread_cpu_s=c/NS, residual_s=(b-a-c)/NS,
                          leader_states=''.join(active[i]['state'] for i in inside),segment=segment))

    check(all(x['wholly_inside_client'] and x['segment'] for x in calls[:4])
          and all(x['ends_after_client'] for x in calls[4:]), 'ambiguous client cutoff')
    segments=[x['segment'] for x in calls[:4]]
    wall=sum(b-a for a,b,*_ in bulk[:4])
    cpu=sum(c for a,b,c,*_ in bulk[:4])
    stats=phase['stats']
    check(stats['nfsd']['thread_set_stable'], 'nfsd churn')
    return dict(client_window_s=(end-origin)/NS,client_received_MiB=phase['smb_bytes']/MIB,
                clock_probe_rtt_ms=[r/1e6 for r,o in clocks],
                offset_midpoint_change_ms=(clocks[1][1]-clocks[0][1])/1e6,
                worker_begin_client_relative_s=relative(snapshots[0]['begin_ns']),
                worker_final_client_relative_s=relative(snapshots[-1]['begin_ns']),
                worker_observation=summary,
                worker_cpu_pct=100*summary['paired_group_cpu_ms']/(1000*summary['elapsed_s']),
                bulk_message_B=size+80,bulk_calls=calls,
                first_four=dict(elapsed_s=wall/NS,thread_cpu_s=cpu/NS,residual_s=(wall-cpu)/NS,
                                thread_cpu_pct=100*cpu/wall,
                                thread_ms_per_payload_MiB=cpu/1e6/(4*size/MIB),
                                within_call_segments={k:sum(s[k] for s in segments) for k in segments[0]},
                                pair_end_to_next_client_recv_s=[[(received[i]-bulk[i+1][1]-o)/NS for o in (hi,lo)] for i in (0,2)]),
                global_bracket=dict(duration_s=stats['interval_s'],busy_pct=stats['busy_pct'],
                                 nfsd_cpu_ms=stats['nfsd']['matched_ms'],softirq_ms=stats['cpu_ms']['softirq'],
                                 global_cesa_irq=stats['irq']['cesa'],warm_verified=phase['warm_verified'],
                                 md_read_sectors=phase['md_read_sectors']))

if __name__=='__main__':
    print(json.dumps(analyse(Path(sys.argv[1])),indent=2))
