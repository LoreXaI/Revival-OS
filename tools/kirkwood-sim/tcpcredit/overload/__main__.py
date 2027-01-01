"""Reproduce the stages separately, using a fresh directory per stage."""
import argparse
from dataclasses import replace
from pathlib import Path
from hashlib import sha256
from .recovery import Load
from .driver import run
from .series import (PHASES, BLIND, METRICS, POLICIES, PRICES, FRAME,
                     grid, reserve, controls, group, attachment, historical,
                     save, summary, check)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['dev','checks','reserve','ack'])
    parser.add_argument('dest',type=Path)
    parser.add_argument('--learning',type=Path)
    out=parser.parse_args()
    folder=out.dest
    folder.mkdir()
    data={}
    report=dict(metrics=METRICS,prices=PRICES,slot_ns=FRAME,groups={})
    if out.stage=='dev':
        if not out.learning:
            parser.error('specify --learning for dev')
        report['phases_us']=PHASES
        report['controls']={c.name:run(c,'ref',PRICES,'rack',[]) for c in controls()}
        for delay,c in grid():
            key=f'{delay}/{c.name}'
            data[key]=group(c,delay,PHASES)
        for row,quiet in zip(data['rack/b1800'],data['rack/b0'],strict=True):
            check(row['ref']['pre']==quiet['ref']['pre'],'predictive inputs differ')
        report['old']=historical(data['20/b1800'],out.learning)
        text=attachment(data)
        (folder/'replica.txt').write_text(text)
        report['replica_sha256']=sha256(text.encode()).hexdigest()
        report['paired']={str(k):data[f'{k}/b1800'][:2] for k in (20,5,1,'rack','uncut')}
    elif out.stage=='ack':
        report['phases_us']=PHASES
        for hold in (4,8,10,12,14,16,20):
            for spacing in (0,4):
                for offset in ((0,2,4) if hold==12 else (0,)):
                    c=Load('ack',block_us=1800,ack_hold_us=hold*1000,gap_slots=spacing,
                           ack_offset_us=offset*1000)
                    data[f'{hold}/{spacing}/{offset}']=group(c,'rack',PHASES)
    elif out.stage=='checks':
        report['phases_us']=PHASES
        base=Load('extra',block_us=1800)
        for label,params in [('simultaneous',dict(at_pulse=True)),('pulse_only',dict(query_phase_us=0)),
                             ('tick1',dict(tick_us=1000)),('ack12',dict(ack_hold_us=12000)),
                             ('defer',dict(defer_us=40000)),('warm1M',dict(warm_kib=1024))]:
            for recovery in ['rack',20]:
                data[f'{recovery}/{label}']=group(replace(base,**params),recovery,PHASES)
    else:
        report['phases_us']=BLIND
        for c in reserve():
            for recovery in ['rack','uncut',20]:
                data[f'{recovery}/{c.name}']=group(c,recovery,BLIND)
    for k,rows in data.items():
        report['groups'][k]=summary(rows)
    report['raw_sha256']=save(folder/'runs.json',data)
    report['doses']=len(POLICIES)*sum(len(v) for v in data.values())
    print(save(folder/'report.json',report),report['doses'])


if __name__=='__main__':
    main()
