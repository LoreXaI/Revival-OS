# SPDX-License-Identifier: GPL-3.0-or-later
"""Check all four reports and export the outcomes and timing of every dose."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
from .series import METRICS, POLICIES, score, summary, check

FIELDS=METRICS+['cpu_ns','drain_ns','polls','peak_queue','ooo','duplicates',
                'loss_ns','drops_before_poll_signal','decision_ns','diverge_ns']
EVENTS=['selection','offer','accepted','withheld','blocked']
PACKETS=['fixed','rack','tlp_new','tlp_repeat','rto']


def export(src,out):
    writer=csv.writer(out,lineterminator='\n')
    writer.writerow(['set','scenario','phase_us','policy',*FIELDS,
                     *['first_'+k+'_ns' for k in EVENTS],*PACKETS,'win','veto','pareto'])
    shared=None
    for stage in ['dev','checks','reserve','ack']:
        path=src/stage
        report=json.loads((path/'report.json').read_text())
        raw=(path/'runs.json').read_bytes()
        check(sha256(raw).hexdigest()==report['raw_sha256'],stage)
        groups=json.loads(raw)
        check({k:summary(v) for k,v in groups.items()}==report['groups'],stage)
        if stage=='checks':
            shared=groups['rack/ack12']
        if stage=='ack':
            check(shared==groups['12/0/0'],'changed ACK control')
        n=0
        for key,rows in groups.items():
            for phase,bundle in zip(report['phases_us'],rows,strict=True):
                for policy in POLICIES:
                    r=bundle[policy]
                    times=[min((f[k] for f in r['times'] if k in f),default=None) for k in EVENTS]
                    guard=score(bundle['ref'],r)
                    if policy!='ref':
                        check(guard==r['guard'],key)
                    writer.writerow([stage,key,phase,policy,*(r.get(k) for k in FIELDS),
                                     *times,*(r['wire'].get(k,0) for k in PACKETS),
                                     *(int(guard[k]) for k in ('win','veto','pareto'))])
                    n+=1
        check(n==report['doses'],stage)


if __name__=='__main__':
    export(Path(sys.argv[1]),sys.stdout)
