# SPDX-License-Identifier: GPL-3.0-or-later
"""Post hoc TCP_INFO contrasts. One observation per socket, including five-GET sessions."""
from collections import defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
from statistics import correlation, median
import sys

from ..analysis import require

MIB = 1 << 20
SOURCES = {0:'MEM03-AA', 1:'MEM03-close-pilot', 2:'MEM03-close-AA',
           4:'SYS01-endurance',5:'SYS01-socket',6:'SYS01-web',7:'SYS01-early',
           9:'SYS01-worker',11:'SYS01-APPv2',12:'ETH06-81d',13:'ETH06-81d',
           14:'ETH06-92',15:'ETH06-92',16:'ETH06-92',21:'ETH06-92',
           17:'ETH06-accounting',18:'ETH06-diag',20:'ETH06-84c'}
KEYS = ('total_retrans','bytes_retrans','bytes_acked','bytes_sent','data_segs_out',
        'total_rto','dsack_dups','reord_seen','total_rto_recoveries','rwnd_limited',
        'sndbuf_limited')


def get(data):
    rows = list(csv.DictReader(io.StringIO(data.decode('ascii'))))
    require(rows[0]['event']=='begin' and rows[-1]['event']=='end' and
            int(rows[-1]['result'])==49*MIB, 'complete GET')
    begin = int(rows[0]['start_ns'])
    sinks, q, peak, cap, total = [begin],0,0,0,0
    for r in rows:
        event = r['event']
        if event == 'submit':
            q += 1
            peak = max(peak,q)
            cap = max(cap,int(r['length']))
        elif event == 'recv':
            q -= 1
            require(q>=0,'depth')
        elif event == 'sink':
            require(total==int(r['offset']) and int(r['result'])==int(r['length']),'sink')
            total += int(r['result'])
            sinks.append(int(r['end_ns']))
    require(q==0 and total==49*MIB and all(b>a for a,b in zip(sinks,sinks[1:])), 'delivery')
    return dict(ns=int(rows[-1]['end_ns'])-begin, peak=peak, cap=cap,
                max_gap_ns=max(b-a for a,b in zip(sinks,sinks[1:])),
                between_ns=max(b-a for a,b in zip(sinks[1:],sinks[2:])))


def dx(first,last,k):
    if first.get(k) is None or last.get(k) is None:
        return None
    d=last[k]-first[k]
    require(d>=0,'counter reset')
    return d


def extract(j,root):
    raw = root.name=='raw'
    pins={}
    def read(path):
        value=path.read_bytes()
        pins[('../' if path.parent!=root else '')+path.name]=sha256(value).hexdigest()
        return value
    def load(path):
        return json.loads(read(path)) if path.is_file() else {}
    rec=load(root/'record.json')
    gate=load(root.parent/'gate.json')['plan'] if raw else {}
    result=load(root.parent/'report.json') if raw else load(root/'result.json')
    require(result.get('status',rec.get('status')) in ('pass','success'), 'original outcome')
    if raw:
        require(result['phase']=='closed','release')
    files = sorted(root.glob('get*.csv'))
    series=[get(read(p)) for p in files]
    require(len(series)==(5 if raw else 1),'dose')
    if j==0:
        endpoints=load(root/'endpoints.json')
        a,b=[endpoints[k]['tcp']['sockets'] for k in ('first','last')]
        require(len(a)==1 and a.keys()==b.keys(),'identity')
        first,last=[next(iter(v.values())) for v in (a,b)]
        ooo=mss=None
    else:
        ep=load(root/'endpoint-pair.json')
        require(ep['status']=='complete','endpoint')
        rows=ep['rows']
        for who in ('nas','pc'):
            require(len({(v[who]['tcp']['cookie'],v[who]['tcp']['inode'])
                         for v in rows})==1,'socket')
        first,last=[v['nas']['tcp'] for v in (rows[0],rows[-1])]
        ooo=dx(rows[0]['pc']['tcp'],rows[-1]['pc']['tcp'],'rcv_ooopack')
        mss=last['snd_mss']
        require(mss==first['snd_mss'],'MSS')
    d={k:dx(first,last,k) for k in KEYS}
    n=d['total_retrans']
    require(rec.get('tcp',{}).get('retrans_delta',n)==n,'original counter')
    dose=len(series)*49
    original=d['data_segs_out']-n if d['data_segs_out'] is not None else None
    require(d['bytes_acked']>=dose*MIB and (original is None or original>0),'acknowledged')
    group=SOURCES[j]
    if j==7:
        group+='-'+root.name.removeprefix('sys01-e08-')
    if j==9:
        group+='-'+('budget' if 'budget' in str(root) else 'r2' if 'r2-lot' in str(root) else 'r3')
    if j==4:
        group+='-'+root.parent.parent.name
    dash=gate.get('dashboard_requests',rec.get('dashboard_requests',rec.get('dashboard_count')))
    arm=gate.get('arm', rec.get('profile',rec.get('arm','D')))
    shape=sorted(set((v['peak'],v['cap']//MIB) for v in series))
    label=f"{group}/{arm}/web={bool(dash) if dash is not None else 'na'}/n={len(series)}/qd-cap={shape}"
    return dict(stratum=label, source=SOURCES[j], pins=pins, gets=series, dose_MiB=dose,
                dashboard=dash, timing_eligible=rec.get('timing_eligible'), mss=mss,
                delta=d, pc_ooo=ooo, original_segments=original, retrans_per_MiB=n/dose,
                retrans_B_per_MiB=d['bytes_retrans']/dose, fast_retrans=None,
                per_10000_original=n*10000/original if original else None,
                rate=dose*1e9/sum(s['ns'] for s in series),
                max_gap_ms=max(s['max_gap_ns'] for s in series)/1e6,
                between_ms=max(s['between_ns'] for s in series)/1e6)


def rank(values):
    order=sorted(values)
    return [order.index(v)+(order.count(v)-1)/2 for v in values]


def corr(x,y):
    if len(set(x))<2 or len(set(y))<2:
        return None
    return round(correlation(x,y),5)


def contrast(rows):
    x=[r['retrans_B_per_MiB'] for r in rows]
    out={}
    for name in ('rate','max_gap_ms','between_ms'):
        y=[r[name] for r in rows]
        r=corr(x,y)
        loo=[corr(x[:i]+x[i+1:],y[:i]+y[i+1:]) for i in range(len(x))]
        defined=[v for v in loo if v is not None]
        out[name]=dict(median=median(y),range=[min(y),max(y)],pearson=r,
                       r2=None if r is None else round(r*r,5),rho=corr(rank(x),rank(y)),
                       leave_one_out=[min(defined),max(defined)] if defined else None,
                       undefined_loo=len(loo)-len(defined))
    return out


def reduce(rows):
    groups=defaultdict(list)
    unique=set()
    for r in rows:
        for name,h in r['pins'].items():
            if name.endswith('.csv'):
                require(h not in unique,'duplicate GET')
                unique.add(h)
        groups[r['stratum']].append(r)
    return dict(sockets=len(rows),gets=len(unique),
                strata={k:dict(n=len(v),metrics=contrast(v) if len(v)>=4 else None)
                        for k,v in sorted(groups.items())})


def run(index):
    rows=[]
    require(len(index)==22,'use frozen inventory')
    for j in SOURCES:
        for path in sorted(index[j]):
            row=extract(j,Path(path))
            rows.append(row)
    require(len(rows)==85 and sum(len(r['gets']) for r in rows)==209,'frozen coverage')
    return dict(schema='eth06-smb-tx-history-v1',post_hoc=True,fit_allowed=False,
                selection_allowed=False,rows=rows,summary=reduce(rows))


if __name__=='__main__':
    print(json.dumps(run(json.loads(Path(sys.argv[1]).read_text())),indent=2,sort_keys=True))
