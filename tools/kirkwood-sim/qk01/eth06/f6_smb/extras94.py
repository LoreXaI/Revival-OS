# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile P4's fixed five-window follow-up with the original ABBA by manifest."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from .physical92 import admitted, MIB, ZERO, pinned, require

BATCH = 'eth06-f6-92-p4-extras-01-r2'
SEAL = 'c500a75adc16553e7464e3225b55f31a26c474375b3b756194ec82aea5546427'
FREEZE = '2ab7e8145b71962bf238d35b7728b80e56866e104e00a00123dfc585591127eb'
DELIVERY = '8aa5b9d8b115673cabad49b7a0a0e58c2bd47e3b10701c80a3ce38966a70678f'
PLAN = [('iov120',1,1),('iov132',1,1),('first128',8,8),('direct120',8,0),('direct120',1,0)]


def verify(folder, seal):
    files = json.loads(pinned(folder/'manifest.json', seal))
    for leaf, digest in files.items():
        p = folder / leaf
        require(p.resolve().is_relative_to(folder.resolve()), 'archive boundary')
        pinned(p,digest)
    return files


def series(row):
    return dict(first_ms=row['first_ns']/1e6, between_ms=row['max_between_ns']/1e6,
                worker_ms=row['worker']['worker_ms'], MiB_s=row['MiB_s'],
                retx=row['tcp']['nas']['total_retrans'])


def contrast(row, baseline):
    require(row['cap_B']==baseline['cap_B'] and baseline['peak_reads']==1 and
            row['trace_sha256']!=baseline['trace_sha256'], 'control')
    a,b=series(row),series(baseline)
    return {k:a[k]-b[k] for k in a}


def replay(base, abba):
    directory=base/BATCH
    files=verify(directory,SEAL)
    gate=json.loads((directory/'gate.json').read_bytes())
    plan=gate['plan']
    block=json.loads((directory/'result.json').read_bytes())
    require(gate['a_freeze_sha256']==FREEZE and gate['session_id']==BATCH
            and plan['delivery_sha256']==DELIVERY and block['status']=='pass'
            and plan['dashboard'] is False and plan['server_traces'] is False
            and plan['network']=='ge0' and plan['fixture_sha256']==ZERO
            and plan['fit_allowed'] is False and plan['bytes']==49*MIB, 'block')
    refs={s['manifest_sha256']:s['id'] for s in abba['ledger'] if s['status']=='pass'}
    controls={row['id']:row for row in abba['admitted']}
    prior=DELIVERY
    rows=[]
    for spec,window,case in zip(PLAN,plan['windows'],block['cases'],strict=True):
        variant,cap,buf=spec
        cap*=MIB
        buf*=MIB
        require(case['id']==window['session_id'] and case['status']=='pass' and
                (variant,cap,buf)==(window['variant'],window['cap'],window['window'])
                and window['argv_tail']==(['-b',str(buf)] if buf else []),'case')
        folder=base/case['id']
        sub=verify(folder,case['manifest_sha256'])
        require(sub['gate.json']==files[window['mode']+'-gate.json'],'child')
        child=json.loads((folder/'gate.json').read_bytes())
        expect=dict(plan,**window,prior_window_sha256=prior,block_gate_sha256=files['gate.json'])
        require(child['plan']==expect and child['a_freeze_sha256']==FREEZE and
                child['session_id']==case['id'] and
                json.loads((folder/'result.json').read_bytes())['gate_sha256']==sub['gate.json'],'chain')
        row=admitted(folder,case['manifest_sha256'],cap,buf)
        require(not buf or row['peak_reads']==1,'explicit QD1')
        deltas={refs[s]:contrast(row,controls[refs[s]]) for s in window['comparison_sha256']}
        require(len(deltas)==2,'two controls')
        prior=case['manifest_sha256']
        rows.append(dict(row,variant=variant,manifest_sha256=prior,dso_sha256=window['dso_sha256'],
                         difference_from_QD1=deltas,recv_order=sorted(range(1,len(row['recv_ns'])+1),
                         key=lambda k:row['recv_ns'][k-1])))
    require(len({r['trace_sha256'] for r in rows})==5,'distinct GETs')
    return dict(schema='eth06-direct-94-v1',block_sha256=SEAL,rows=rows,
                fit_allowed=False,provider_attested=False,selection_allowed=False)


if __name__=='__main__':
    baseline=Path(sys.argv[2]).read_bytes()
    require(sha256(baseline).hexdigest()=='f7f065c93b8b6a8dbe2ff56ee8db6322b18c49e921edda8b70bd37c1200dde99','ABBA')
    print(json.dumps(replay(Path(sys.argv[1]),json.loads(baseline)),
                     indent=2,sort_keys=True,allow_nan=False))
