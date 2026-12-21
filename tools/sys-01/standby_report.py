# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce QK idle captures. Separate eligibility, ATA probes and publication."""
from collections import Counter, defaultdict
from decimal import Decimal
import json
from pathlib import Path
import struct
import sys
from eth06.observer.idle import reduce
from integrated_report import observations
from sync_reduce import extract, need


def one(folder):
    row = extract(folder, 'ref')
    lo, hi = row['bounds_ns']
    text = (folder/'console').read_text()
    need('QK_IDLE_DONE' in text and 'Kernel panic' not in text and 'rtorrent main' in text
         and text.count('[nfsd]')==2 and '/samba-s1/smbd -F' in text, 'service set')
    history, = [json.loads(s[4:]) for s in text.splitlines() if s.startswith('QKH ')]
    receipts = history['receipts']
    need(history['evaluated_id'] == receipts[-1]['id'] and
         all(r['current'] and not r['expired'] and r['policy_match'] and
             r['disks']==2 and r['mode']=='normal' for r in receipts), 'receipt')
    runs = defaultdict(list)
    for line in row['lines']:
        if line.startswith('QKS '):
            _, t, pid, source, op, *args = line.split()
            runs[pid].append((int(Decimal(t)*10**9), source, op, args))
    consumed = set()
    reused = {}
    power = [[], []]
    for pid, run in runs.items():
        terminal = run[-1][2]
        if terminal == 'reuse':
            stamp = int(run[-1][3][0])
            age = run[-1][0]//10**9-stamp
            need(0 <= age < 35 and stamp not in consumed and
                 all(x[1]=='thermal' for x in run) and
                 [x[2] for x in run]==['begin','admitted','reuse'] and
                 any(r['input_uptime']==stamp and r['evaluated']<=run[-1][0]//10**9
                     for r in receipts), 'reuse without proof')
            consumed.add(stamp)
            reused[pid] = age
        for ns,_,op,args in run:
            if op == 'power' and ns <= hi:
                need(args[1]=='90','power')
                power[int(args[0])].append(ns)
            need(op!='smart','unexpected SMART')
    # Never reclassify a reused receipt as a newly evaluated generation.
    trimmed = [s for s in row['lines'] if not (s.startswith('QKS ') and s.split()[2] in reused)]
    out = observations(dict(row,lines=trimmed), receipts)
    active = {int(p):r[-1][2] for p,r in runs.items() if lo < r[0][0] <= hi}
    tree, exit_codes = {}, {}
    samples = Counter()
    for t,parent,pid,k,_ in struct.iter_unpack('<QQII24s',(folder/'events').read_bytes()):
        if k in (70,84):
            tree[pid] = pid if pid in active else tree.get(parent)
            if tree[pid] is not None and lo<t<=hi:
                samples[tree[pid]] += 1
        if k==88 and pid in active:
            exit_codes[pid] = parent
    for pid in set(active)-set(exit_codes):
        need(runs[str(pid)][0][0] > hi-30*10**9, "unexplained censoring")
        active[pid] = "censored"
    need(all(code==(75*256 if active[p] in ('lock8','lock9') else 0)
             for p,code in exit_codes.items()),'health exit')
    by_kind = {op:sorted(samples[p] for p,k in active.items() if k==op)
               for op in set(active.values())}
    full = reduce.analyze(folder,2047,True)
    windows = full['windows']['300']
    pic = [lo,*row['pic_ns'],hi]
    need(len(power[0])==len(power[1]) and all(len(x)>1 for x in power), 'power coverage')
    out.update(health_task_trees=by_kind, health_tasks=sum(samples.values()),
               total_tasks=row['tasks'], reuse_age_s=list(reused.values()),
               attempts=len(active), receipts_including_outside_window=len(receipts),
               guest_switch_accounted_ns=sum(v[5] for v in windows.values()),
               guest_switch_by_service=windows,
               max_pic_gap_including_edges_ns=max(b-a for a,b in zip(pic,pic[1:])),
               pic_cycles=row['pic_cycles'],pic_actions=len(pic)-2,
               max_probe_interval_ns=max(b-a for seq in power for a,b in zip(seq,seq[1:])),
               probe_return_ns=power, window_ns=[lo,hi], markers=[
                   s[4:] for s in text.splitlines() if s.startswith('QKE ')],
               input_sha256=row['pins'],console_trace_sha256=row['source_digests'])
    return out


if __name__ == '__main__':
    print(json.dumps({Path(p).name:one(Path(p)) for p in sys.argv[1:]}, indent=2, sort_keys=True))
