#!/usr/bin/env python3
"""Verify already collected QK-01 families and decompose the supervisor tree."""
import collections
import hashlib
import json
from pathlib import Path
import re
import struct
import sys


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(c, path):
    raw = (path/'events').read_bytes()
    log = (path/'console').read_bytes()
    assert sha(raw) == c['trace_sha256'] and sha(log) == c['console_sha256']
    txt = log.decode().replace('\r', '')
    start, end = [int(re.search('^MARK '+x+r' (\d+)', txt, re.M)[1]) for x in ('open', 'close')]
    supervisor = int(re.search(r'^ROOT supervise (\d+)', txt, re.M)[1])
    born, closed, executed = {}, {}, collections.defaultdict(list)
    for t, value, pid, kind, cmd in struct.iter_unpack('<QQII24s', raw):
        if chr(kind) in 'FT':
            assert pid not in born
            born[pid] = t,value
        elif chr(kind)=='E':
            executed[pid].append(cmd.partition(b'\0')[0].decode('ascii'))
        elif chr(kind)=='X':
            closed[pid] = t,value
    labels = {'revival-discovery':'discovery', 'S55revival-observer':'observer',
              'revival-smb-read-write':'smb'}
    group = {supervisor: 'skeleton'}
    jobs = collections.defaultdict(list)
    waves = collections.defaultdict(list)
    ends = {}
    counts = collections.defaultdict(collections.Counter)
    for pid,(birth,parent) in born.items():
        name = group.get(parent)
        if name is None:
            continue
        for img in executed[pid]:
            if img in labels:
                name = labels[img]
                if start<birth<=end:
                    assert executed[pid] == ['timeout',img]
                    waves[name].append(pid)
                    ends[pid] = closed[pid]
        group[pid] = name
        if start<birth<=end:
            jobs[name].append(pid)
            counts[name].update(executed[pid])
    measured = {}
    for family, ids in jobs.items():
        measured[family] = dict(tasks=len(ids), exec=sum(counts[family].values()),
                                images=dict(counts[family]))
        if family in waves:
            results = collections.Counter()
            for p in waves[family]:
                results[str(ends[p][1])] += 1
            measured[family].update(launches=len(waves[family]), wait_status=dict(results))
    for label in ('supervise','discovery'):
        data = c['windows']['300'][label]
        rows = [r for g,r in measured.items() if (g=='discovery')==(label=='discovery')]
        assert (sum(r['tasks'] for r in rows), sum(r['exec'] for r in rows))==(sum(data[:2]),data[2])
    return measured


if __name__ == '__main__':
    docs = Path(sys.argv[1]).read_bytes()
    cases = json.loads(docs)['cases']
    records = {name:read(c,Path(sys.argv[2])/name) for name,c in cases.items() if name.endswith(('-a','-b'))}
    assert len(records)==8
    one = next(iter(records.values()))
    assert all(r == one for r in records.values())
    assert all(one[g]['wait_status'] == {'768':18} for g in ('observer','smb'))
    print(json.dumps(dict(profile='SYS-01 probe2 300s', traces_sha256=sha(docs),
                          boot_ids=sorted(records), per_boot=one, fit_allowed=False),
                     sort_keys=True, indent=2))
