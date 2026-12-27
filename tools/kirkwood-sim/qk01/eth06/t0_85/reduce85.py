# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile the six sealed attempts before comparing any prediction."""
from collections import Counter
import json
from pathlib import Path
import sys

from ..f5_84.freeze import PROFILE, pack
from ..f5_84.project import project
from .. import gro
from .capture import classic, manual_rx
from .controls import metrics
from .evidence import read, require
from .window import window, LABELS

MOTHER = 'eth06-t0-85-val'
SEAL = 'e6abe8a8e5d4066229c29f51fe2a4c84684a1e082331f86b7579f1aeb111d212'
FORECAST = 'f9393ad59f9751131b86e2356604f5f76b65204cfcdbbfff541a56533998c9ea'
PROFILE_PIN = '10948457b91f8ca4244b25c3b25fd3f2938894e8b03c1f410a17f6cd94bc2356'
BASE = 'bc234aaa310c76348c68f4e38fc13256eca5325d'
IP_LIMIT = 'Traffic inside the SNMP bracket. SSH and guards also use GE0.'


def lag(tx):
    """Lower bound on lag already accumulated before starting the next block."""
    period = 10**9 // (16 * tx['rate_MiB_s'])
    marks = tx['progress_ns']
    require(len(marks) == tx['MiB'] and marks == sorted(marks), 'MiB progress')
    n, late = max(((i, t-tx['start_ns']-period*16*i)
                   for i,t in enumerate(marks[:-1], 1)), key=lambda v:v[1])
    bound = max(0, late)
    require(bound <= tx['lag_ns'], 'impossible lag')
    return dict(max_lag_ns=tx['lag_ns'], max_block_gap_ns=tx['gap_ns'],
                lower_bound_ns=bound, after_MiB=n if bound else None,
                slack_to_max_ns=tx['lag_ns']-bound, process_cpu_ns=tx['cpu_ns'],
                MiB_step_error_ns=[t-tx['start_ns']-(16*i-1)*period
                                   for i,t in enumerate(marks,1)])


def pacing(folder, manifest, item):
    flows = []
    for path in sorted(folder.glob('*/pair.json')):
        pin = manifest[str(path.relative_to(folder.parent))]
        p = json.loads(read(path,pin))
        tx, rx = (p['details'][k] for k in ('tx','rx'))
        require(tx['verified'] and rx['verified'] and p['status']=='complete'
                and p['result']['tx']['tcp']['bytes_acked']==tx['MiB'] << 20,
                'diagnostic dose')
        tcp = p['result']['tx']['tcp']
        flows.append(dict(lag(tx), rx_max_block_gap_ns=rx['gap_ns'],
                          rto=tcp['total_rto'], retrans=tcp['total_retrans'],
                          retrans_B=tcp['bytes_retrans'], pair_sha256=pin))
    require(max(f['max_lag_ns'] for f in flows)==item['pacing_max_sender_lag_ns']>100_000_000,
            'pacing witness')
    return flows


def load(root):
    close = json.loads(read(root/'F5-85-CONSOLIDATO.json', SEAL))
    require(close['validation_mother']==MOTHER and close['loads_repeated'] is False
            and close['fit_allowed'] is False and not close['forecast_consulted_by_b'],
            'parent or split')
    origins = {}
    attempted = set()
    boots = set()
    for alias,pin in close['manifests'].items():
        folder = root/alias
        manifest = json.loads(read(folder/'manifest.json',pin))
        for filename,digest in manifest.items():
            path = folder/filename
            require(path.resolve().is_relative_to(folder.resolve()), 'alias escape')
            read(path,digest)
        gate, run = [json.loads(read(folder/n,manifest[n])) for n in ('gate.json','result.json')]
        require(gate.get('validation_mother',gate['parent']) == MOTHER
                and gate['parent']==alias==run['parent'] and gate['authorization'] is True
                and (gate['forecast_sha256'],gate['profile_sha256']) == (FORECAST,PROFILE_PIN)
                and gate['storage_io_allowed'] is False and gate['fit_allowed'] is False,
                'gate or frozen profile')
        boots.add(gate['boot_sha256'])
        for r in run['cases']:
            name = r['id']
            if any(k.startswith(name+'/') and k.endswith('/pair.json') for k in manifest):
                attempted.add(name)
            origins[name] = (alias,manifest,r)
    require(len(boots)==1 and attempted == {w['id'] for w in close['windows']},
            'extra attempt or mixed boot')
    return close, origins, boots.pop()


def reduce(root):
    close, origins, boot = load(root)
    cases, data = [], []
    expected = [(c,p) for c in PROFILE['order'] for p in LABELS if p!='t0-f25' or c=='rx-single']
    last = -1
    for i, ((case,phase),w) in enumerate(zip(expected, close['windows'], strict=True),1):
        alias, manifest, r = origins[w['id']]
        folder = root/alias/w['id']
        require((w['index'],w['case'],w['phase'],w['alias'])==(i,case,phase,alias)
                and w['owner_return'] and w['safety_postflight']
                and w['source_status']==r['status'] and w['manifest_sha256']==close['manifests'][alias],
                'window order or handoff')
        out = dict(index=i,case=case,phase=phase,alias=alias,status=w['status'])
        data.append(out)
        if w['status'] == 'excluded':
            out['reason'] = w['reason']
            if w['reason']=='pacing':
                out['diagnostic'] = pacing(folder,manifest,w)
            if phase=='t0':
                cases.append(dict(id=case,status='invalid',reason=w['reason']))
            continue
        require(w['guard_sha256']==manifest[w['id']+'/guard.json'], 'guard receipt')
        row, rx, spans = window(folder.parent,manifest,r,boot,2,PROFILE_PIN,
                                externally_attested=True,alias=alias)
        require(min(x for x,_ in row['h3_ns'])>last, 'cross-window clock')
        last = max(y for _,y in row['h3_ns'])
        out.update(metrics=metrics(row,case), spans=spans, outer_irq=row['ge0_irq'])
        if rx:
            out['proxy'] = gro.proxy(rx)
            for edge in ('before','after'):
                try:
                    gro.snapshot((folder/(edge+'.ipv4-namespace.raw')).read_text())
                except ValueError as exc:
                    require(str(exc)=='traffic inside snapshot','other IP failure')
                    out['ipv4_missing'] = IP_LIMIT
            require('ipv4_missing' in out, 'inspect IP scope')
        if 'poll' not in row:
            continue
        bank = classic(*row['poll'],row['ifindex'])
        bank['source']='physical'
        out['bank']=bank
        if phase=='t0-f25':
            out['f25']=manual_rx(*row['events'])
            require(bank['totals']['rx_desc']>=out['f25']['coverage']['rx_data_packets'],'T0 coverage')
            out['f25']['source']='physical'
        elif phase=='t0':
            values = project(case,row,bank,row['ifindex'],rx_flows=rx)['values']
            cases.append(dict(id=case,status='complete',values=values,
                              missing_reason={k:IP_LIMIT for k,v in values.items() if v is None}))
    require([c['id'] for c in cases]==PROFILE['order'] and
            Counter(r['status'] for r in data)==Counter(complete=14,excluded=3),'split')
    session = dict(parent=MOTHER,boot_sha256=boot,receipt_sha256=SEAL,cases=cases)
    receipt = dict(schema='eth06-t0-observations-v1',forecast_sha256=FORECAST,
                   profile_sha256=PROFILE_PIN,freeze_commit=BASE,sessions=[session])
    return receipt, dict(schema='eth06-observed-85-v1',source_sha256=SEAL,
                         manifests=close['manifests'],fit_allowed=False,windows=data)


if __name__ == '__main__':
    receipt, data = reduce(Path(sys.argv[1]))
    for name,value in [('receipt-private',receipt),('observed',data)]:
        with (Path(sys.argv[2])/(name+'.json')).open('xb') as f:
            f.write(pack(value))
