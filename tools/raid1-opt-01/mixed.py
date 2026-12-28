#!/usr/bin/env python3
"""Read only archived Direct120 deliveries and optional synchronous MD samples."""
import argparse
import csv
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median

MIB = 1 << 20
ZERO = 'aad1a238b705cba837f47119f42a40f58d4271ebc33fff0be04eed37bc908c62'


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def get(root):
    def load(name):
        return json.loads((root / (name + '.json')).read_bytes())

    raw = root / 'get.csv'
    with raw.open(newline='') as f:
        rows = list(csv.DictReader(f))
    need([r['event'] for r in rows] == ['begin'] + ['eligible', 'submit', 'recv', 'sink'] * 49 + ['end'],
         'complete Direct120 sequence')
    p = load('projection')
    digest = sha256(raw.read_bytes()).hexdigest()
    need(p['trace_sha256'] == digest and p['max_depth'] == 1 and p['digest'] == ZERO,
         'trace, depth or content')
    need(p['cipher_id'] == 1 and p['max_read'] == MIB, 'cipher or size')
    start = int(rows[0]['start_ns'])
    end = int(rows[-1]['end_ns'])
    need(end - start == p['duration_ns'] and end > start, 'GET interval')
    need(all(int(r['status']) == 0 for r in rows), 'read status')
    delivered = []
    previous = start
    for i in range(49):
        eligible, submit, recv, sink = rows[1+4*i:5+4*i]
        for r in (eligible, submit, recv, sink):
            need(previous <= int(r['start_ns']) <= int(r['end_ns']), 'event order')
            previous = int(r['end_ns'])
        for r in (submit, recv, sink):
            need(int(r['offset']) == i*MIB and int(r['length']) == MIB, 'offset or length')
        need(int(sink['file_bytes']) == (i+1)*MIB and int(recv['result']) == MIB, 'short read')
        need(int(recv['seq']) == int(submit['seq']) == i+1, 'sequence')
        delivered.append(previous - start)
    need(previous <= end, 'last sink')
    worker = load('worker')
    a, b = worker['boundaries']
    need(worker['verified'] and worker['period_hz'] == 100 and a['worker'] == b['worker']
         and a['end_ns'] <= start <= end <= b['start_ns'], 'worker')
    tcp = [r['nas']['tcp'] for r in load('endpoint-pair')['rows']]
    need(len(tcp) == 2 and tcp[0]['cookie'] == tcp[1]['cookie'], 'single TCP socket')
    counters = {k: tcp[1][k]-tcp[0][k] for k in ('total_retrans','bytes_retrans',
                'total_rto','dsack_dups','data_segs_out') if all(type(t.get(k)) is int for t in tcp)}
    sample = dict(trace_sha256=digest, elapsed_ns=end-start, delivered_ns=delivered,
                  worker_ticks=[sum(x[k] for k in ('user_ticks','system_ticks')) for x in (a,b)],
                  tcp_nas_delta=counters)
    return sample, start, end


def stats(ns):
    ms = [x/1e6 for x in ns]
    return dict(n=len(ms), median_ms=median(ms), p95_ms=sorted(ms)[ceil(len(ms)*.95)-1],
                max_ms=max(ms), ge500=sum(x >= 500 for x in ms))


def service(sample):
    t = sample['delivered_ns']
    elapsed = sample['elapsed_ns']
    need(len(t) == 49 and 0 < t[0] < t[-1] <= elapsed, 'delivery times')
    gaps = [b-a for a,b in zip([0]+t, t)]
    need(min(gaps) > 0, 'monotonic deliveries')
    patterns = {}
    for threshold in (150, 200):
        # Exclude first delivery and unbracketed final interval. Peaks are strict.
        peaks = [i for i in range(1,len(gaps)-1) if
                 gaps[i] > max(threshold*10**6, gaps[i-1], gaps[i+1])]
        intervals = [(t[b]-t[a])/1e9 for a,b in zip(peaks, peaks[1:])]
        step = [b-a for a,b in zip(peaks, peaks[1:])]
        patterns[str(threshold)] = dict(read_numbers=[i+1 for i in peaks],
            elapsed_s=intervals, steps=step, near_second=sum(.9<=x<=1.1 for x in intervals),
            eight_reads=step.count(8))
    return dict(rate_MiB_s=49e9/elapsed, first_ms=t[0]/1e6, all=stats(gaps),
                internal=stats(gaps[1:]), peaks=patterns,
                worker_wider_ms=10*(sample['worker_ticks'][1]-sample['worker_ticks'][0]))


def pair(a,b):
    # /proc/uptime is reported to centiseconds. Include one unit at either end.
    low = b['uptime']-a['uptime_end']-.01
    high = b['uptime_end']-a['uptime']+.01
    need(0 < low <= high, 'bracket')
    dose = (b['done_kib']-a['done_kib'])/1024
    need(dose > 0, 'no MD progress')
    ticks = [y-x for x,y in zip(a['cpu'][:8], b['cpu'][:8], strict=True)]
    need(min(ticks) >= 0 and sum(ticks)>0, 'CPU')
    active = sum(ticks)-ticks[3]-ticks[4]
    members = []
    for first,last in zip(a['members'], b['members'],strict=True):
        delta = [y-x for x,y in zip(first,last,strict=True)]
        need(delta[0]>0 and delta[2]>0, 'member progress')
        members.append(dict(read_ops=delta[0], merged=delta[1], read_sectors=delta[2],
                            write_sectors=delta[6], read_await_ms=delta[3]/delta[0],
                            weighted_queue_range=[delta[10]/(1000*s) for s in (high,low)]))
    return dict(span_s=[low,high], dose_MiB=dose, rate_range_MiB_s=[dose/high,dose/low],
                busy_pct=100*active/sum(ticks), iowait_pct=100*ticks[4]/sum(ticks),
                all_work_cpu_ms=active*10, members=members,
                irq={k:b['irq'][k]-v for k,v in a['irq'].items() if v is not None})


def extract(root):
    state = json.loads((root/'result.json').read_bytes())
    need(all(state.get(k) is True for k in ('cleanup_verified','guards_verified',
         'listener_verified','preflight_verified','postflight_verified')), 'excluded GET')
    parent = json.loads((root.parent/'result.json').read_bytes())
    need(all(parent.get(k) is True for k in ('timing_eligible','listener_release_verified',
         'native_release_verified','remote_cleanup_verified')), 'excluded batch')
    sample, start, end = get(root)
    edges = {}
    for side in ('before','client-before','client-after','after'):
        path = root / (side+'-active96.json')
        record = json.loads(path.read_bytes())
        raw = path.with_suffix('.jsonl').read_bytes()
        frame = record['frame']
        need(sha256(raw).hexdigest() == record['raw_sha256'] and frame == json.loads(raw),
             'active source')
        need(frame['sync_action'] == 'check' and frame['guard_verified'] and frame['coherent']
             and frame['degraded'] == frame['ext4_errors'] == frame['mismatch_cnt'] ==
             frame['forced_shutdown'] == 0, 'MD guard')
        need(frame['test_smb_connections'] == int(side.startswith('client-'))
             and frame['smb_nfs_connections']==[0,0], 'connections')
        ids = (frame['boot_sha256'],frame['array_diskseq'],[m['diskseq'] for m in frame['members']])
        if not edges:
            identity = ids
        need(ids == identity, 'devices')
        edges[side] = dict(raw_sha256=record['raw_sha256'],
            pc_from_get_ns=[record[k]-start for k in ('begin_ns','end_ns')],
            members=[m['stat'] for m in frame['members']],
            **{k:frame[k] for k in ('uptime','uptime_end','done_kib','cpu','irq','array_stat')})
    return dict(sample=sample, edges=edges)


def reduce(data):
    e = data['edges']
    order = ('before','client-before','client-after','after')
    times = [n for s in order for n in e[s]['pc_from_get_ns']]
    need(times == sorted(times) and times[3] <= 0 < data['sample']['elapsed_ns'] <= times[4],
         'full GET enclosed')
    phases = {k:pair(e[a],e[b]) for k,a,b in (
        ('setup',*order[:2]),('enclosing',*order[1:3]),('withdrawal',*order[2:]),
        ('outer',order[0],order[3]))}
    # The enclosing delta bounds the work during the GET, not its exact rate.
    return dict(application=service(data['sample']), intervals=phases,
                upper_md_during_get_MiB_s=phases['enclosing']['dose_MiB']*1e9/data['sample']['elapsed_ns'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    opt = cli.parse_args()
    data = extract(opt.source) if opt.source.is_dir() else json.loads(opt.source.read_bytes())['data']
    print(json.dumps(dict(data=data, result=reduce(data)),indent=2,sort_keys=True))
