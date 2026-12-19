#!/usr/bin/env python3
"""Read private JSONL or event-length trace, emit aggregate metrics only."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

EVENTS = {'encrypt', 'decrypt', 'shape-fallback', 'encrypt-busy-fallback',
          'decrypt-busy-fallback', 'encrypt-transport-fallback',
          'decrypt-transport-fallback', 'missing-driver', 'auth-rejected'}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def provider(raw):
    """No directional assumption for shape-fallback, no conversion to useful bytes."""
    check(0 < len(raw) <= 4 * 1024 * 1024 and raw.endswith(b'\n'), 'empty, truncated or oversized trace')
    counts = Counter()
    for line in raw[:-1].split(b'\n'):
        m = re.fullmatch(rb'([a-z-]+) (0|[1-9][0-9]{0,9})', line)
        check(m is not None, 'invalid trace syntax')
        event, size = m[1].decode('ascii'), int(m[2])
        check(event in EVENTS and size <= 2**32-1, 'invalid trace field')
        check(event != 'missing-driver' or size == 0, 'unexpected driver event')
        check(event not in {'encrypt', 'decrypt'} or size <= 131072, 'unexpected successful offload length')
        counts[(event, size)] += 1
    return dict(events=[dict(event=name, length_B=n, count=count)
                        for (name, n), count in sorted(counts.items())],
                trace_bytes=len(raw), event_count=counts.total(),
                attribution='observed provider events, unknown completeness, no per-READ identity')


def series(rows):
    check(2 <= len(rows) <= 61, 'invalid sample count')
    first, last = rows[0], rows[-1]
    master, hz = first['master'], first['hz']
    check(master > 1 and hz > 0, 'invalid identity or tick rate')
    elapsed = (last['begin_ns'] - first['begin_ns']) / 1e9
    check(elapsed > 0, 'invalid interval')
    stamps = []
    peaks = defaultdict(dict)
    counts, matched, unstable = Counter(), Counter(), 0
    values = defaultdict(Counter)
    master_start = None
    for i, row in enumerate(rows):
        check((row['sample'],row['master'],row['hz']) == (i,master,hz), 'sequence, identity or tick rate changed')
        check(row['begin_ns'] <= row['end_ns'] and (not i or rows[i-1]['end_ns'] <= row['begin_ns']), 'unordered timestamps')
        snapshot = {}
        for g in row['groups']:
            if not g['stable']:
                unstable += 1
                continue
            key = g['pid'],g['start']
            check(key not in snapshot, 'duplicate process identity')
            snapshot[key] = g
            role = 'master' if g['pid'] == master else 'other'
            if role == 'master':
                if master_start is None:
                    master_start = g['start']
                check(g['alias'] and g['start'] == master_start, 'master changed')
            counts[key] += 1
            for field in ('VmRSS','VmHWM','RssAnon','VmSize','VmData','threads'):
                if field in g:
                    peaks[key][field] = max(peaks[key].get(field,0), g[field])
        check((master,master_start) in snapshot, 'master absent')
        stamps.append(snapshot)
    for a,b in zip(stamps,stamps[1:]):
        for key in a.keys() & b.keys():
            matched[key] += 1
            for field in ('ut','st','minflt','majflt','voluntary_ctxt_switches','nonvoluntary_ctxt_switches'):
                if field not in a[key] or field not in b[key]:
                    continue
                delta = b[key][field] - a[key][field]
                check(delta >= 0, 'counter decreased')
                values[key][field] += delta
                values[key][field+'_coverage'] += 1
    def ticks(k):
        return values[k]['ut'] + values[k]['st']
    def record(k):
        v = values[k]
        def summed(field):
            return v[field] if matched[k] and v[field+'_coverage'] == matched[k] else None
        return dict(role='master' if k[0] == master else 'other',
                    observations=counts[k], paired_intervals=matched[k],
                    user_ms=1000*v['ut']/hz if matched[k] else None,
                    system_ms=1000*v['st']/hz if matched[k] else None,
                    minflt=summed('minflt'), majflt=summed('majflt'),
                    leader_voluntary=summed('voluntary_ctxt_switches'),
                    leader_involuntary=summed('nonvoluntary_ctxt_switches'),
                    sampled_maxima=peaks[k])
    def inclusive(data):
        return sum(sum(g[f] for f in ('ut','st','cut','cst')) for g in data.values()
                   if g['pid']==master or g['ppid']==master)
    alternative=inclusive(stamps[-1])-inclusive(stamps[0])
    irq=[r['cesa_irq'] for r in rows]
    valid_irq=all(n is not None for n in irq) and all(a<=b for a,b in zip(irq,irq[1:]))
    return dict(samples=len(rows), elapsed_s=elapsed, hz=hz,
                max_snapshot_ms=max(r['end_ns']-r['begin_ns'] for r in rows)/1e6,
                sampler_cpu_ms_at_last_snapshot=last['observer_cpu_ns']/1e6,
                global_cesa_irq=irq[-1]-irq[0] if valid_irq else None,
                runqueue_delay_ms=None,
                missed=sum(r['missed'] for r in rows), unstable=unstable,
                paired_group_cpu_ms=sum(ticks(k) for k in counts)*1000/hz,
                endpoint_master_and_direct_children_estimate_ms=alternative*1000/hz,
                processes=[record(k) for k in sorted(counts,key=lambda k:(k[0]!=master,-ticks(k)))],
                coverage='partial, adjacent matches only, endpoint estimate overlaps, memory KiB per process')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['samples','trace'])
    p.add_argument('file',type=Path)
    p.add_argument('--seconds',type=int,help='expected number of 1 s intervals')
    args=p.parse_args()
    with args.file.open('rb') as f:
        raw = f.read(4*1024*1024+1)
    if args.mode=='trace':
        result=provider(raw)
    else:
        check(len(raw)<=4*1024*1024 and raw.endswith(b'\n'), 'oversized or truncated samples')
        result=series([json.loads(l) for l in raw.splitlines()])
        if args.seconds is not None:
            check(result['samples']==args.seconds+1,'truncated window')
    print(json.dumps(result, indent=2))
