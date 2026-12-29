#!/usr/bin/env python3
"""Replay diskstats and shared IRQ deltas. Inputs are admitted solo.py runs."""
import argparse
import itertools
import json
from pathlib import Path
from solo import summary, diff, need


def extract(root, pin, variant):
    s = summary(root, pin, variant)
    frames = []
    for row in map(json.loads, (root/'check.jsonl').read_bytes().splitlines()):
        frames.append(dict(t=row['uptime'], end=row['uptime_end'], done_KiB=row['done_kib'],
                           irq=row['irq']['storage'], stat=[m['stat'] for m in row['members']]))
    out = dict(variant=variant, archive_sha256=pin, frames=frames)
    total = replay(out)['total']
    need(total['reads']==s['total']['reads'] and total['irq']==s['total']['irq']['storage']
         and total['dose_MiB']==s['total']['dose_MiB'], 'solo disagreement')
    return out


def interval(a, b):
    span = b['t']-a['t']
    dose = (b['done_KiB']-a['done_KiB'])/1024
    irq = b['irq']-a['irq']
    need(span>0 and dose>0 and irq>0 and a['t']<=a['end']<b['t']<=b['end'], 'edges')
    members = []
    for left,right in zip(a['stat'],b['stat'],strict=True):
        d = diff(left,right)
        reads, merges, sectors, read_ms = d[:4]
        need(len(d)==17 and min(d[:8]+d[9:])>=0 and min(left[8],right[8])>=0 and
             reads>0 and sectors>0 and d[4]==d[6]==d[11]==d[13]==d[15]==0,'diskstats')
        members.append(dict(reads=reads, merges=merges, sectors=sectors, read_ms=read_ms,
                            weighted_ms=d[10], mean_depth=d[10]/(1000*span),
                            reads_s=reads/span, reads_MiB=reads/dose,
                            merges_s=merges/span, merges_MiB=merges/dose,
                            mean_KiB=sectors/(2*reads), units64_per_read=sectors/(128*reads),
                            residue_sectors=sectors-128*(reads+merges)))
    reads = sum(x['reads'] for x in members)
    sectors = sum(x['sectors'] for x in members)
    merges = sum(x['merges'] for x in members)
    return dict(range_KiB=[a['done_KiB'],b['done_KiB']], duration_s=span, dose_MiB=dose,
                mean_KiB=sectors/(2*reads), reads=reads, merges=merges, irq=irq,
                reads_s=reads/span, reads_MiB=reads/dose, irq_s=irq/span, irq_MiB=irq/dose,
                ops_plus_merges_MiB=(reads+merges)/dose, members=members)


def replay(src):
    f = src['frames']
    need(len(f)==9 and all(len(a['stat'])==2 for a in f), 'geometry')
    windows = [interval(a,b) for a,b in zip(f,f[1:])]
    return dict(total=interval(f[0],f[-1]), windows=windows,
                inflight=[[a['stat'][j][8] for a in f] for j in (0,1)])


def compare(inputs):
    runs = {x['variant']:replay(x) for x in inputs}
    need(len(runs)==len(inputs), 'duplicate variant')
    regions = {}
    for (a,x),(b,y) in itertools.combinations(runs.items(),2):
        i,j = x['total']['range_KiB']
        k,l = y['total']['range_KiB']
        lo,hi = max(i,k),min(j,l)
        # Intersect progress, never interpolate disk counters to manufacture edges.
        edges = sorted({n for w in x['windows'] for n in w['range_KiB']} &
                       {n for w in y['windows'] for n in w['range_KiB']})
        regions[a+'-'+b] = dict(common_MiB=max(0,hi-lo)/1024,
                                 intersection_KiB=[lo,hi] if hi>lo else [], matched_edges_KiB=edges)
    return dict(runs=runs, regions=regions)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--extract',nargs=3,metavar=('ROOT','PIN','VARIANT'))
    mode.add_argument('--compare',nargs='+',type=Path)
    opt = p.parse_args()
    if opt.extract:
        path,pin,tag = opt.extract
        result = extract(Path(path),pin,tag)
    else:
        result = compare([json.loads(f.read_bytes()) for f in opt.compare])
    print(json.dumps(result,sort_keys=True,indent=2))
