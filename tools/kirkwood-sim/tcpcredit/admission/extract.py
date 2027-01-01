# SPDX-License-Identifier: GPL-3.0-or-later
"""One line per dose and compact, replayable summaries. No hardware inputs."""
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
from .overlap import FIELDS, judge, ordinary
from ..overload.series import score, check, save

CLOCK=['signal_ns','flying','selection','offer','withheld','accepted','blocked',
       'send_ns','arrival_ns','loss_ns','later_loss_ns','first','later']
EXTRA=['cpu_ns','drain_ns','polls','ring_peak','peak_queue','pause_polls','pause_drained']
BG=['max_wait_ns','first_ns','max_ns','p99_ns','fair','debt_jobs','used_ns','decisions','overhead_ns']


def row(name,case,arm,r,ref):
    guard=score(ref,r)
    svc=judge(ref,r)
    if arm!='ref':
        check(guard==r['protection'] and svc==r['service'],'changed score')
    bg=r['background'] or {}
    check(bg.get('used_ns')==(ref['background'] or {}).get('used_ns'),'different background')
    check(bg.get('release_ns')==(ref['background'] or {}).get('release_ns'),'release')
    click=dict(r)
    for k in ('selection','offer','withheld','accepted','blocked'):
        click[k]=min((x[k] for x in r['times'] if k in x),default=None)
    click['later_loss_ns']=next((t for i,t,_ in r['bursts'] if i>0),None)
    return [name,case,arm,*(click.get(k) for k in CLOCK+FIELDS+EXTRA),
            *(bg.get(k) for k in BG),json.dumps(r['per_reader_ns']),json.dumps(r['debt']),
            *(int(g[k]) for g,k in [(guard,'win'),(guard,'veto'),(guard,'pareto'),
                                     (svc,'win'),(svc,'veto')])]


def summarize(rows,arm):
    selected=[(d['ref'],d[arm]) for d in rows]
    metrics=FIELDS+EXTRA
    return dict(n=len(rows),median_delta={k:median(b[k]-a[k] for a,b in selected) for k in metrics},
                protection=sum(b['protection']['win'] for _,b in selected),
                veto=sum(b['protection']['veto'] for _,b in selected),
                pareto=sum(b['protection']['pareto'] for _,b in selected),
                admission=sum(b['service']['win'] for _,b in selected),
                admission_veto=sum(b['service']['veto'] for _,b in selected))


def extract(folder,out):
    summary={}
    with (out/'doses.csv').open('x',newline='') as f:
        csvout=csv.writer(f,lineterminator='\n')
        csvout.writerow(['set','scenario','arm',*CLOCK,*FIELDS,*EXTRA,*('bg_'+k for k in BG),
                         'readers_ns','remaining_55ms','protect','veto','pareto','admit','admit_veto'])
        for stage in ('lead','work','reserve'):
            raw=(folder/stage/'runs.json').read_bytes()
            data=json.loads(raw)
            check(ordinary(data)==json.loads((folder/stage/'ordinary.json').read_text()),'02B')
            item=dict(sha256=sha256(raw).hexdigest(),ordinary=ordinary(data),groups={},timing={},
                      doses=sum(len(test) for test in data.values()))
            for case,test in data.items():
                for label,r in test.items():
                    csvout.writerow(row(stage,case,label,r,test['ref']))
                if stage=='lead':
                    times={int(k):r for k,r in test.items() if k.lstrip('-').isdigit()}
                    item['timing'][case]={k:sorted(t for t,r in times.items() if not r[k])
                            for k in ('first','later') if test['ref'][k]}
                    item['timing'][case]['protect']=sorted(t for t,r in times.items() if r['protection']['win'])
            for family in sorted({k.split('/')[0] for k in data}):
                tests=[v for k,v in data.items() if k.split('/')[0]==family]
                stats={a:summarize(tests,a) for a in tests[0] if a!='ref' and (a=='0' or not a.lstrip('-').isdigit())}
                stats['range_ref']={k:max(r['ref'][k] for r in tests)-min(r['ref'][k] for r in tests)
                                    for k in FIELDS}
                item['groups'][family]=stats
            summary[stage]=item
    print(save(out/'summary.json',summary))


if __name__=='__main__':
    extract(*map(Path,sys.argv[1:]))
