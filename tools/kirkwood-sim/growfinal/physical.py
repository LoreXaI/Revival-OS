# SPDX-License-Identifier: GPL-3.0-or-later
"""GROW-PHY-01: measured H3 profile, separate from the frozen threshold replay."""
import argparse
import json
from math import isclose, ceil
from pathlib import Path
from statistics import mean

from dataset import Campaign, lines, validate
from read04.dataset03 import git, ROOT, delivery_windows
from read04.first import M, require, sha

REV = '3fa8a98bbdd8ae2d7852976672845b712a0b2b8a'
BASE = 'wiki/docs/testing/evidence/grow-phy-01/v1/'
SUMS = '69f984035f3e8f0dedfc9b4b1bb2c1930348deff02e95ab8686e55fea29cfd2f'
PATCH = '8613ab9758b9ad1a82442fd40146c19b71ecc2bf10493716c92e4bbd4ccf6d1c'
STORE = ROOT.parents[1]/'wiki/docs/testing/evidence/grow-threshold-01'
FORECAST = '184e7a4dfa5b808ed70543e19cdfcd26d38eed74b5f081e7912d94a52d673b39'
CURRENT = 'E256-M16'
LOTS = {'G512-rsync':14, 'G512-clean':9, 'E256':17, 'E256-P10':3}
SCOPES = {'P1':'local', 'P2':'ordinary', 'P3':'random_advice_sequential_read',
          'P4':'large_request', 'P5':'sequential_advice', 'P6':'http_range',
          'P7':'peer480', 'P8':'peer500', 'P9':'seek_pause', 'P10':'warm_prefix',
          'P10mix':'warm_prefix_peer'}
METRICS = ('MiB_s','after32_MiB_s','first_ms','p95_ms','p99_ms','reads','sectors',
           'busy_ms_MiB','irq','raw_surplus_KiB','READ','nfsd_READ','concurrency','secondary_ms')


def extract():
    """Only import committed public data, never invoke acquisition tools."""
    def blob(name):
        return git('show',REV+':'+BASE+name)

    sums = blob('SHA256SUMS.txt')
    require(sha(sums)==SUMS, 'source list')
    require(sha(git('show',REV+':kernel/grow512-191/e256-m16.patch'))==PATCH==
            sha((ROOT/'growfinal/patches/E256.patch').read_bytes()),'kernel delta')
    lots = {}
    for line in sums.decode().splitlines():
        digest,name = line.split()
        raw = blob(name)
        require(sha(raw)==digest,name)
        label = name.removesuffix('.json')
        if label in LOTS:
            series = json.loads(raw)
            require(series['series']==label and len(series['rows'])==LOTS[label],label)
            lots[label] = [reduce_row(r) for r in series['rows']]
    require(lots.keys()==LOTS.keys(),'series')
    return lots


def reduce_row(row):
    r = dict(row)
    p = r['profile']
    require(p in SCOPES and r['MiB']==264 and
            r['reader_ok' if p=='P1' else 'verified'],r['test'])
    # Total wall time may include a final syscall after delivery of the last MiB.
    t = r.pop('delivery_ns')
    require(len(t)==264 and 0<t[0]<t[-1]<=r['elapsed_ns'],'coverage')
    gaps = [b-a for a,b in zip(t,t[1:])]
    ordered = sorted(gaps)
    require(ordered[0]>0,'clock')
    r.update(last_ns=t[-1],p50_ms=ordered[131]/1e6,
             stalls50=sum(n>=50000000 for n in gaps),
             sectors=sum(m[1] for m in r['members'].values()))
    mib = r.get('pair_MiB',264)
    require(r['reads']==sum(m[0] for m in r['members'].values()) and
            isclose(r['sectors']/2-1024*mib,r['raw_surplus_KiB']),'member totals')
    check = dict(first_ms=t[0]/1e6, MiB_s=264e9/r['elapsed_ns'],max_ms=max(gaps)/1e6,
                 after32_MiB_s=232e9/(t[-1]-t[31]), busy_ms_MiB=r['busy_ticks']*10/mib)
    for q in (95,99):
        check[f'p{q}_ms']=ordered[ceil(q*len(gaps)/100)-1]/1e6
    require(all(isclose(r[k],v,rel_tol=1e-10) for k,v in check.items()),'reduction')
    if p=='P6':
        require(r['status']==206,'P6 HTTP range')
    if p=='P2':
        require((r['READ'],r['request_KiB'],r['client_B'],r['bdi_KiB'],r['advice'])==
                (2112,128,264*M,128,'ordinary'),'P2 geometry')
    # The original archive retains per-MiB clocks and raw phase snapshots.
    return {k:v for k,v in r.items() if k not in ('edges','arrival_MiB')}


def group(rows):
    a = {k:mean(r[k] for r in rows) for k in METRICS if all(r.get(k) is not None for r in rows)}
    a.update(n=len(rows), worst_ms=max(r['max_ms'] for r in rows),
             pooled_KiB=a['sectors']/2/a['reads'],stalls50=sum(r['stalls50'] for r in rows))
    return a


def report(lots):
    require(lots.keys()==LOTS.keys(),'physical series only')
    profiles = {}
    for p in SCOPES:
        groups = {k:[r for r in v if r['profile']==p] for k,v in lots.items()}
        before = 'G512-clean' if groups['G512-clean'] else 'G512-rsync'
        if not groups['E256']:
            continue
        a,b = (group(groups[k]) for k in (before,'E256'))
        delta = {k:b[k]-a[k] for k in a.keys() & b.keys() if k not in ('n','stalls50')}
        profiles[p] = dict(reference=before, G512=a, M16=b, delta=delta,
                           pct={k:100*d/a[k] for k,d in delta.items() if a[k]})
    require(len(profiles)==10,'profiles')
    spreads = {}
    for metric in ('MiB_s','after32_MiB_s'):
        def span(mode):
            values = [profiles[p][mode][metric] for p in ('P2','P4','P5')]
            return max(values)-min(values)
        g,e = span('G512'),span('M16')
        spreads[metric]=dict(G512=g,M16=e,change_pct=100*(e/g-1))
    # Nearest synthetic demand only. Apparent concurrency is not an imposed depth.
    raw = (STORE/'v1/replay.json').read_bytes()
    require(sha(raw)==FORECAST,'preserve prior forecast')
    prior = json.loads(raw)
    comparisons = {}
    for p,key in [('P2','long 128/2/50'),('P3','long 128/1/50'),('P4','long 256/2/50')]:
        case = prior['clock'][key]
        results = {}
        for value,field in [('MiB_s','MiB_s'),('cpu_ms_MiB','busy_ms_MiB'),
                            ('storage_ops','reads'),('p99_ms','p99_ms')]:
            i = prior['columns'].index(value)
            x,y = [case[m]['observed_schedule'][i] for m in ('G512','M16')]
            measured = profiles[p]['delta'][field]
            results[field] = dict(model_G512=x,model_M16=y,model_delta=y-x,
                                  measured_delta=measured,measured_minus_model=measured-(y-x))
        comparisons[p] = dict(proxy=key, metrics=results)
    # The service annex has different listeners and startup policies. Never
    # substitute those rates for production SMB or dashboard TLS measurements.
    exclusions = dict(smb_cesa='isolated smbd without REVIVAL_CCM_LAB=afalg',
                      https_chacha20='test listener negotiated TLS_AES_256_GCM_SHA384')
    return dict(candidate=REV,active=CURRENT,profiles=profiles,spread_P2_P4_P5=spreads,
                excluded_as_performance_reference=exclusions,
                diagnostic_only=comparisons,additional_P10=[r['test'] for r in lots['E256-P10']])


def campaign(lots):
    c = Campaign()
    for label,rows in lots.items():
        mode = CURRENT if label.startswith('E256') else 'G512'
        for i,r in enumerate(rows):
            p = r['profile']
            # Keep client clocks and drained machine counters in different domains.
            w = delivery_windows(dict(r, elapsed_ns=r['last_ns'], p100_ms=r['max_ms']))
            assumptions = dict(lot=label, ordinal=i+1, window=r['test'], reader_sha256=r['source_sha256'],
                               fit_allowed=False,validation_allowed=False,
                               source=REV+':'+BASE+label+'.json',purpose='retrospective_physical')
            # v1 windows cannot overlap. Preserve the NAS frame in the companion
            # observations, never assign its counters to the delivery interval.
            c.add(dict(family_id='grow-phy-01',workload=p,arrival_model=SCOPES[p],
                       hardware_revision='TS-419P+ 88F6282', topology=dict(cores=1,fs='ext4',md='RAID1'),
                       offered_load=dict(useful_bytes=264*M,request_KiB=r.get('request_KiB'))),
                  dict(driver_stage='H3-1.91',md_profile='MD128',
                       instrumentation=dict(profile=mode,tail_KiB=256 if mode==CURRENT else 128,
                                            threshold_MiB=16)),
                  dict(source_kind='physical',session_id='grow-phy-01-'+mode,split='train',
                       replica=i,status='success',coverage_ns=r['elapsed_ns'],
                       formula_version='grow-phy-01-v1',assumptions=assumptions),
                  w,[dict(censored=False,progress=True,useful_bytes=264*M)])
    require(len(c.freeze())==sum(LOTS.values()),'unique doses')
    return c


def supplements(c, lots):
    # Join across clocks by aperture, never by assuming matching time origins.
    timeline = []
    matrix = ['run_id\tseries\ttest\treads\tsectors\tbusy_ticks\tframe_s']
    for run in c.data['runs']:
        a = run['assumptions']
        label = a['lot']
        row = lots[label][a['ordinal']-1]
        require(row['source_sha256']==a['reader_sha256'], 'join')
        timeline.append(dict(run_id=run['run_id'],series=label,observation=row))
        matrix.append('\t'.join(map(str,[run['run_id'],label,row['test'],row['reads'],
                                          row['sectors'],row['busy_ticks'],row['frame_s']])))
    return {'timeline.jsonl':lines(timeline),'matrix.tsv':('\n'.join(matrix)+'\n').encode()}


def load():
    raw = (STORE/'phy-v1/observations.json').read_bytes()
    require(sha(raw)=='9cdc5976f42e64df0de24cbe62e2a47e62aee1fbc1c6dc73e66e3bb739222542',
            'physical archive')
    return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extract',action='store_true',help='check candidate Git objects')
    parser.add_argument('--dataset',type=Path,help='new external directory')
    args=parser.parse_args()
    base=STORE/'phy-v1'
    lots=load()
    if args.extract:
        require(extract()==lots,'published observations')
    summary=report(lots)
    if args.dataset:
        refs=[dict(path=str(p.relative_to(ROOT.parents[1])),sha256=sha(p.read_bytes()))
              for p in (base/'observations.json',STORE/'v1/replay.json',Path(__file__).resolve())]
        require(not args.dataset.resolve().is_relative_to(ROOT.parents[1]),'external destination')
        args.dataset.mkdir()
        c=campaign(lots)
        files=['growfinal/physical.py','read04/dataset03.py','dataset','schemas/v1.json']
        m=c.write(args.dataset,git_sha=git('rev-parse','HEAD').decode().strip(),
                  dirty=bool(git('status','--porcelain','--',*files)),
                  source_refs=refs,license='GPL-3.0-or-later',supplements=supplements(c,lots))
        require(validate(args.dataset)==m,'dataset')
    print(json.dumps(summary,indent=2,sort_keys=True,allow_nan=False))


if __name__=='__main__':
    main()
