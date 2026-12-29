#!/usr/bin/env python3
"""Compare preparation prior to GET with the isolated check. No parameter fitting."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from custody import verify
from mixed import need, pair
from prefix import CHILD, PARENT

SOLO = '64b4d4ee0208acbb3140aecacf90b36c80b67763c2b0fc75573862974b0dd871'


def collect(lab):
    solo = lab / 'phy-01-r2/physical/md96/phy01-r2-md96-solo-03'
    batch = lab / 'raid1-opt-01/b/raid1-opt-01-mixed96-04'
    child = batch / (batch.name+'-smb')
    sizes = [verify(r, pin) for r, pin in ((solo, SOLO), (batch, PARENT), (child, CHILD))]
    frames = [json.loads(v) for v in (solo/'check.jsonl').read_bytes().splitlines()]
    need(len(frames) == 9, 'plateau')
    with (child / 'get-prefix.csv').open() as f:
        first = next(csv.DictReader(f))
    need(first['event'] == 'begin', 'begin')
    start = int(first['start_ns'])
    identity = None

    def clean(f, count=None):
        nonlocal identity
        need(f['coherent'] and f['guard_verified'] and f['sync_action'] == 'check' and
             f['smb_nfs_connections'] == [0, 0] and f.get('test_smb_connections') == count and
             f['mismatch_cnt'] == f['degraded'] == f['ext4_errors'] == f['forced_shutdown'] == 0,
             'frame')
        ids = f['boot_sha256'], f['array_diskseq'], [m['diskseq'] for m in f['members']]
        if identity is None:
            identity = ids
        need(identity == ids, 'identity')
        fields = ('uptime', 'uptime_end', 'cpu', 'irq', 'done_kib')
        return dict(members=[m['stat'] for m in f['members']], **{k:f[k] for k in fields})

    setup = []
    for count, name in enumerate(('before', 'client-before')):
        p = child / (name+'-active96.json')
        record = json.loads(p.read_bytes())
        raw = p.with_suffix('.jsonl').read_bytes()
        need(record['raw_sha256'] == sha256(raw).hexdigest() and json.loads(raw) == record['frame']
             and record['begin_ns'] < record['end_ns'] < start, 'before GET')
        setup.append(dict(clean(record['frame'], count), before_get_ns=start-record['end_ns']))
    return dict(pins=[SOLO, PARENT, CHILD], files=sizes, preparation=setup, solo=list(map(clean, frames)))


def reduce(data):
    need(data['pins'] == [SOLO, PARENT, CHILD] and data['files'] == [21, 19, 34], 'source')
    solo, prep = data['solo'], data['preparation']
    need(len(solo) == 9 and len(prep) == 2 and prep[0]['before_get_ns'] > prep[1]['before_get_ns'] > 0,
         'window')
    need(solo[0]['done_kib'] <= prep[0]['done_kib'] < prep[1]['done_kib'] <= solo[-1]['done_kib'],
         'region')
    out = {}
    for key, frames in [('isolated', solo), ('preparation', prep)]:
        a, b = frames[0], frames[-1]
        m = pair(a, b)
        ticks = [end-start for start,end in zip(a['cpu'][:8],b['cpu'][:8],strict=True)]
        out[key] = dict(m, user_pct=100*ticks[0]/sum(ticks),
                        all_busy_ms_per_MiB=m['all_work_cpu_ms']/m['dose_MiB'],
                        member_reads_per_MiB=sum(d['read_ops'] for d in m['members'])/m['dose_MiB'])
    return out


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    p = cli.parse_args().source
    data = collect(p) if p.is_dir() else json.loads(p.read_bytes())['data']
    print(json.dumps(dict(data=data, result=reduce(data)), indent=2, sort_keys=True))
