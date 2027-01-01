"""Steady cold extended test. Preserve A+B replay timing and vary the producer."""
import json
from pathlib import Path
import sys
import hashlib
from collections import defaultdict


def simulate(kind, step, phase, lost=(), gap=0, ttl=120, horizon=1800):
    # Initial complete reading at 0, acknowledged start; no natural I/O, no
    # wake or anomalies, other member standby. One-second resolution.
    full = last_admin = live = publication = thermal = observation = 0
    hot = dropped = peak = stale = reads = polls = reuse = lag = 0
    unified = kind == 'C'
    for t in range(1, horizon+1):
        if t % 300 == 0 and t not in lost:
            if unified and full > last_admin and t-full <= ttl and t-publication <= 75:
                reuse += 1
                lag = max(lag,t-full)
            else:
                polls += 1
                if kind != 'REF':
                    last_admin = live = t
        if (t-phase) % step == 0 and not (600 <= t < 600 + gap * step):
            publication = t
            if kind != 'REF' and t-live <= 375 and t-max(last_admin,full) >= 210:
                reads += 1
                full = t
                if unified:
                    live = t
            thermal = max(full,last_admin)
            observation += 2
        peak = max(peak,t-thermal)
        stale += t-thermal > 300
        dropped += t-publication > 75
        hot += t-thermal > 300 or t-publication > 75
    return dict(polls=polls, renewed=reads, reused=reuse, passive=observation,
                acquisition_cdb=polls*5+reads*7, d0=polls+reads,
                total=observation+polls*5+reads*7, oldest_s=peak, reused_age_s=lag,
                thermal_expired_s=stale, publication_expired_s=dropped, unsafe_input_s=hot)


def matrix():
    cases={}
    for step in (30,32,33):
        for label,lost,gap in [('steady',(),0), ('skip1',(600,),0), ('skip3',(600,900,1200),0),
                               ('stop1',(),1), ('stop3',(),3), ('stop14',(),14)]:
            for kind,ttl in [('REF',0),('AB',0),('C',120),('C',60),('C',210)]:
                if ttl in (60,210) and label!='steady':
                    continue
                rows=[simulate(kind,step,i,lost,gap,ttl) for i in range(step)]
                cases[f'{step}-{label}-{kind}{ttl or ""}']={k:[min(r[k] for r in rows),max(r[k] for r in rows)] for k in rows[0]}
    for step,safe,lost in [(30,238,389),(32,240,415),(33,241,395)]:
        assert cases[f'{step}-steady-AB']['oldest_s'][1]==safe
        assert cases[f'{step}-skip1-AB']['oldest_s'][1]==lost
        for label in ('steady','skip1','skip3','stop1'):
            assert cases[f'{step}-{label}-C120']['unsafe_input_s']==[0,0]
        assert cases[f'{step}-stop3-C120']['publication_expired_s'][0]>0
        assert cases[f'{step}-stop14-C120']['thermal_expired_s'][0]>0
    return cases


def extract(folder):
    folder=Path(folder)
    raw=(folder/'run/console').read_bytes()
    receipt=json.loads((folder/'run/end.json').read_bytes())
    if receipt['console']!=hashlib.sha256(raw).hexdigest() or b'SMART01-PASS' not in raw or b'FINISH rc=0' not in raw:
        raise ValueError('incomplete guest')
    rows=defaultdict(list)
    evidence=[]
    for line in raw.decode().splitlines():
        if line.startswith('CPU '):
            _,label,n,ticks,tasks,t0,t1=line.split()
            rows[label].append([int(n),int(ticks),int(tasks),round((float(t1)-float(t0))*1000)])
        if line.startswith(('DB ','PROFILE ','PROFILES-PASS','REBUILD ','UPDATED ','TRACE ','DIFF ','PASS ','DATA ','SMART01','SMARTDB','keeper ','OPT04 RAM','VERIFIED','FINISH')):
            evidence.append(line)
    costs={}
    for key,pair in rows.items():
        assert len(pair)==2
        count,cpu,tasks,elapsed=map(sum,zip(*pair))
        costs[key]=dict(raw=pair,cpu_ms=round(cpu*10/count,3),elapsed_ms=round(elapsed/count,3),tasks=tasks/count)
    assert costs
    return dict(receipt=receipt, observations=evidence, costs=costs)


def report(base,db):
    a=extract(base)
    b=extract(db)
    obs=b['observations']
    for label in ('power','scheduler','full','identify'):
        for variant in ('ref','twin','builtin','ignore'):
            entry,=[line for line in obs if line.startswith(f'DB {label} {variant} ')]
            _,_,_,rc,cdb,d0,_,regex,execs,version=entry.split()
            extra=0 if variant=='ignore' or label=='power' else 502
            assert int(regex)==extra+(804 if variant in ('ref','twin') else 0)
            assert int(execs)==extra and int(version)==int(extra>0)
            assert int(rc)==0 and int(d0)==int(label in ('scheduler','full'))
            assert int(cdb)==dict(power=1,scheduler=5,full=7,identify=2)[label]
    assert all(x in obs for x in ('DIFF ignore maxtor','DIFF ignore samsung','SMARTDB-PASS','OPT04 RAM keeper PASS'))
    for case,rc in (('checksum',0),('strict-checksum',4),('strict-io',4),('guard0',90),('guard1',90),('guard2',91)):
        for mode in ('ref','twin','builtin','ignore'):
            entry,=[line for line in obs if line.startswith(f'DB {case} {mode} ')]
            assert int(entry.split()[3])==rc
    return dict(baseline=a, final=b, raw_order=['N','CPU ticks incl reaped children (10ms)','guest task creations','elapsed ms'],
                limits='ARM926, synthetic responses, counter quantization. No Feroceon timings or hardware ATA latency.')


if __name__=='__main__':
    print(json.dumps(report(*sys.argv[1:]) if len(sys.argv)>1 else matrix(),sort_keys=True,indent=2))
