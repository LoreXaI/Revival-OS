# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the QK-01 birth calendar before and after the storage-only fix."""
from pathlib import Path
import argparse
import json
import re
import struct
from . import reduce, replay

CASES = ('stock','reference','work-stock','work-ref')
FIELDS = ('birth_bins','creation_deltas','console_sha256','trace_sha256')
GROUPS = ('cron_health','storage','events','supervise')


def need(ok, text):
    if not ok:
        raise ValueError(text)


def extract(root):
    cases = {}
    for case in CASES:
        folder = root/case
        stat = reduce.analyze(folder,2047,True)
        text = (folder/'console').read_text()
        need('QK_AUTO_READY' in text and 'QK_IDLE_DONE' in text and
             'Kernel panic' not in text and text.count('[nfsd]')==2,'profile')
        worker = None
        rows = re.findall(r'^QK_LOAD (\d+) (\d+) (\d+) (\d+) (\d+)$',text,re.M)
        need(len(rows)==int(case.startswith('work-')),'load')
        if rows:
            pid, checksum, late, peak, end = map(int, rows[0])
            need(f'ENDED {pid} 0\n' in text, 'worker not reaped')
            need(end < int(re.search(r'^MARK close (\d+)',text,re.M)[1]),'load incomplete')
            cpu = max(v for _,v,p,c,_ in struct.iter_unpack('<QQII24s',(folder/'events').read_bytes())
                      if p==pid and c==ord('S'))
            worker = dict(chunks=2900, bytes_per_chunk=131072, late=late,
                          peak_ns=peak,guest_ns=cpu)
        cases[case] = {k:stat[k] for k in FIELDS}
        cases[case].update(guest=stat['windows']['300'],worker=worker,
                           pic_cycles=len(stat['cycles']))
    return dict(cases=cases,fit_allowed=False,physical=False,schema='sys01-qk-fix-v1')


def report(data):
    need(data['schema']=='sys01-qk-fix-v1' and data['fit_allowed'] is False
         and data['physical'] is False and set(data['cases'])==set(CASES),'scope')
    cases = data["cases"]
    for field in ("console_sha256","trace_sha256"):
        need(len({c[field] for c in cases.values()})==len(CASES) and
             all(re.fullmatch(r"[a-f0-9]{64}",c[field]) for c in cases.values()),"provenance")
    rows = {}
    for label,case in data['cases'].items():
        worker = case['worker']
        need((worker is not None)==label.startswith('work-'),'worker')
        if worker:
            need((worker['chunks'],worker['bytes_per_chunk'])==(2900,131072)
                 and 0<=worker['late']<=2900 and worker['guest_ns']>0,'geometry')
        for k,bins in case['birth_bins'].items():
            need(len(bins)==300 and all(type(n)==int and n>=0 for n in bins),'time')
            need(sum(bins)==sum(case['guest'][k][:2]),'birth mismatch')
        arrivals, health = replay.playback(case)
        all_totals = replay.total(case['guest'])
        need(sum(all_totals[:2])==sum(arrivals),'missing group')
        tracked = replay.total({k:case['guest'][k] for k in GROUPS})
        need(sum(health)==sum(sum(case['guest'][k][:2]) for k in GROUPS[:2]),'storage')
        rows[label]=dict(total_tasks=sum(arrivals), health_tasks=sum(health),
            tracked_tasks=sum(tracked[:2]), tracked_guest_ns=tracked[5],
            all_guest_ns=all_totals[5],pic_cycles=case['pic_cycles'],worker=worker)
    pairs={}
    for name,l,r in [('idle',*CASES[:2]),('load',*CASES[2:])]:
        pairs[name]={k:rows[r][k]-rows[l][k] for k in rows[l] if k!='worker'}
    return dict(schema=data['schema'],fit_allowed=False,physical=False,
                measured_groups=GROUPS,rows=rows,fix_minus_stock=pairs)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--extract',type=Path)
    source.add_argument('--replay',type=Path)
    args=parser.parse_args()
    result=extract(args.extract) if args.extract else report(json.loads(args.replay.read_bytes()))
    print(json.dumps(result,sort_keys=True,indent=2))
