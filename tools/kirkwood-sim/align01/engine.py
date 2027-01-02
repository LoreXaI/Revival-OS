# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile the offline calendar into a temporary directory, int64 ns everywhere."""
from ctypes import CDLL, c_int, c_void_p
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import numpy as np
from pipeline01.replay import archived, compare
from pipeline01.chain import simulate
from read04.first import require

INPUT='rpc depth workers width tail first credit ack think wire media setup pressure outage penalty size prep hot message'.split()
OUTPUT='ns first_ns p99_ns max_ns ios unused span wait_ns hits'.split()
IX={s:i for i,s in enumerate(INPUT)}
OX={s:i for i,s in enumerate(OUTPUT)}

def tick(rate):
    return int(np.ceil(62500000/rate))

def case(**changes):
    values=dict(rpc=2,depth=2,workers=2,width=8,tail=2,first=262,credit=16,ack=200000,
                think=0,wire=tick(110),media=tick(100),setup=50000,pressure=9999,outage=-1,
                penalty=0,size=264*16,prep=0,hot=0,message=0)
    require(not changes.keys()-values.keys(),'unknown variable')
    return [(values|changes)[k] for k in INPUT]

class Engine:
    def __init__(self,threads=1):
        self.threads=threads
        with TemporaryDirectory() as d:
            lib=d+'/grid.so'
            run(['cc','-fPIC','-shared','-Wall','-Wextra','-Werror','-O3','-fopenmp',
                 str(Path(__file__).with_name('grid.c')),'-o',lib],check=True)
            lib=CDLL(lib)
            self.call=lib.batch
            self.call.argtypes=(c_void_p,c_void_p,c_int,c_int)
            self.call.restype=None
            self.record=lib.record
            self.record.argtypes=tuple(self.call.argtypes)+(c_void_p,)
            self.record.restype=None

    def __call__(self,a,clock=None):
        x=np.ascontiguousarray(a,dtype=np.int64)
        require(x.ndim==2 and x.shape[1]==len(INPUT) and 0<self.threads<=16,'shape')
        y=np.zeros((len(x),len(OUTPUT)),np.int64)
        args=x.ctypes.data,y.ctypes.data,len(x),self.threads
        if clock is None:
            self.call(*args)
        else:
            c=np.ascontiguousarray(clock,dtype=np.int64)
            require(c.shape==(264*16+32+263,) and len(x)%263==0,'clock shape')
            self.record(*args,c.ctypes.data)
        return y

def parity(e):
    from itertools import product
    rows=[]
    for rpc,depth,workers,p,credit in product((64,128,256,512),(1,2,4),(1,2),(-128,-64,0,64),(128,1024)):
        rows.append((case(rpc=rpc//64,first=262+p//64,depth=depth,workers=workers,credit=credit//64),
                     simulate(rpc,depth,workers,phase=p,socket=credit)))
    for a,(_,b) in zip(e([r[0] for r in rows]),rows,strict=True):
        for i,k in enumerate(('total_ms','first_ms','rest_p99_ms','max_ms')):
            require(abs(a[i]/1e6-b[k])<.00011,(k,a,b))
        require(list(a[4:6])==[b['grants'],b['unused_KiB']],'IO parity')
    return len(rows)

def validate(e):
    verified=parity(e)
    a=archived()
    c=compare(a)
    rows=a['rows']
    hold={}
    for k,r in rows.items():
        if k not in ('long-a','http-followup/http-cold','http-followup/https-aes-cold') and r['group'] not in ('single','prior'):
            continue
        if 'ops' in r:
            rpc=2 if r['KiB_rpc']<192 else 4
            cfg=dict(wire=tick(c['hot'][rpc*64]['warm_rest_MiB_s']),rpc=rpc)
        else:
            rate={'long-a':1e8,'http-followup/http-cold':rows['http/http-get']['rest_MiB_s'],
                  'http-followup/https-aes-cold':rows['http/https-get']['rest_MiB_s']}[k]
            cfg=dict(rpc=1,wire=max(1,tick(rate)),depth=8)
        out=e([case(**cfg,first=p,media=tick(c['rate'])) for p in (260,261,262,263)])
        def span(y):return [round(float(f(y)),4) for f in (min,max)]
        hold[k]=dict(observed_MiB_s=r['MiB_s'],observed_rest=r['rest_MiB_s'],
                     modeled_total=span(264e9/out[:,0]),modeled_rest=span(263e9/(out[:,0]-out[:,1])),
                     observed_p99=r['p99_ms'],modeled_p99=span(out[:,2]/1e6),
                     ios=sum(r['member_reads']),modeled_ios=span(out[:,4]),RPC=r.get('ops'),
                     extra_reader_RPC=8 if k in ('nfs-2','nfs-3') else 0,
                     modeled_RPC=264*16//cfg['rpc'] if 'ops' in r else None)
    ram={n:v['delivery']['rest_MiB_s'] for n,v in a['ram'].items()}
    error={}
    for mode in ('total','rest','p99','ios'):
        obs={'total':'observed_MiB_s','rest':'observed_rest','p99':'observed_p99','ios':'ios'}[mode]
        delta=[]
        for r in hold.values():
            lo,hi=r['modeled_'+mode]
            x=r[obs]
            delta.append(max(lo-x,0,x-hi)/x*100)
        error[mode]=dict(within=sum(d==0 for d in delta),n=len(delta),
                         median_min_error_pct=round(float(np.median(delta)),3),
                         worst_min_error_pct=round(max(delta),3))
    return dict(controlled_parity=verified,calibration={k:rows[k] for k in
                ('long-b','bdi-3-256','bdi-4-128','http/http-get','http/https-get','http-followup/https-chacha')},
                scale=c['rate'],external=hold,errors=error,ram_rest=ram,
                partial={k:rows[k] for k in ('bdi-1-128','bdi-2-256')})

if __name__=='__main__':
    import json
    print(json.dumps(validate(Engine()),sort_keys=True,indent=1))
