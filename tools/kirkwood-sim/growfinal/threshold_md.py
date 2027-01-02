# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe the unmodified READ-04 member picker. No devices or kernel changes."""
from pathlib import Path
import json
from unittest.mock import patch

from diagv3.hdd import overlap
from read04 import front
from read04.first import require, sha
from read04.opportunity import FIELDS
from pipeline01 import concurrency
from align01 import mixed, paired
from .threshold_peer import MODES, GEOMETRIES, trial

ARCHIVE = Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence/raid1-read-04/convergence-v1'
M, MS = front.M, front.MS


def receipt(name, pins):
    file = ARCHIVE/(name+'.json')
    raw = file.read_bytes()
    pins[name] = sha(raw)
    require(f'{pins[name]}  {file.name}' in (ARCHIVE/'SHA256SUMS.txt').read_text().splitlines(),name)
    return json.loads(raw)


def plan(mode, page):
    # The tables are private to this process. Restore globals before playback.
    start = MODES[mode]+4*(page+32)
    with patch.object(mixed,'START',start), patch.object(paired,'START',start):
        return list(paired.plan(0,4096,0,False,front.END,None,mode='B' if mode=='G512' else '256'))


def single(mode, page, q, cap=110):
    r = front.service('native',cap=cap,queue_kib=q,schedule=plan(mode,page))
    require(r['commands'][1]==0 and r['data_both_ms']==0 and not sum(r['jumps']),'contiguous file')
    return r


class Trace:
    """Observe event queue insertions after selection, never alter the MD decisions."""
    def __init__(self, sizes):
        self.pop, self.push = concurrency.heappop, concurrency.heappush
        self.t = 0
        self.offset = [0,0]
        self.stop = [n*M for n in sizes]
        self.count = [[0,0],[0,0]]
        self.kib = [[0,0],[0,0]]
        self.changes = [0,0]
        self.prev = [None,None]
        self.head = [None,None]
        self.ready = [0,0]
        self.jumps = [0,0]
        self.pending, self.service, self.useful = [], [], []

    def observe_pop(self, heap):
        row = self.pop(heap)
        if len(row)==4:
            self.t, self.stage, self.reader, _ = row
        return row

    def observe_push(self, heap, row):
        if len(row)==3:
            end,d,sector = row
            i = self.reader
            base = (1+i)*1024*M
            lba = base + self.offset[i]
            n = sector//2-lba
            require(self.stage==1 and n in (128,512) and sector%2==0,'unaligned or non-contiguous')
            jump = self.head[d] is not None and self.head[d]!=lba
            start = max(self.t,self.ready[d])
            positioning = 10*MS if self.head[d] is None or jump else 0
            data = start+positioning+50000
            require(data+front.duration(n,100)==end,'time accounting')
            useful = max(0,min(self.stop[i]-self.offset[i],n))
            if useful:
                self.useful.append((d,data,data+(end-data)*useful//n))
            self.pending.append((d,self.t,end))
            self.service.append((d,start,end))
            self.count[i][d] += 1
            self.kib[i][d] += n
            self.offset[i] += n
            self.changes[i] += int(self.prev[i] is not None and self.prev[i]!=d)
            self.prev[i] = d
            self.ready[d] = end
            self.head[d] = lba+n
            self.jumps[d] += int(jump)
        return self.push(heap,row)

    def finish(self, result):
        require(result['jumps']==self.jumps and result['disk_KiB']==list(map(sum,zip(*self.kib))),'trace')
        require(result['both']==round(sum(self.stop)*1e9/M/self.t,3),'transfer end')
        require(all(o>=s for o,s in zip(self.offset,self.stop)),'coverage')
        pend,busy,data = [overlap(x,self.t)['both_ns'] for x in (self.pending,self.service,self.useful)]
        require(0<=data<=busy<=pend<=self.t,'overlap')
        return dict(both=result['both'],first_ms=result['first_ms'],jumps=self.jumps,
                    switches=self.changes,commands=self.count,KiB=self.kib,
                    pending_ms=round(pend/MS,4),service_ms=round(busy/MS,4),
                    useful_ms=round(data/MS,4),useful_pct=round(100*data/self.t,4),
                    delivery_ms=round(self.t/MS,4),tail_KiB=sum(self.offset)-sum(self.stop),
                    drain_ms=round(max(0,max(self.ready)-self.t)/MS,4))


def pair(mode,page,ports,q,delay,pattern,legacy=False,extra=0):
    sizes = (264,1 if pattern=='short' else 264)
    trace = Trace(sizes)
    options = dict(ports=ports,queue=q,delay_us=delay,sizes=sizes,rate=110 if ports==1 else 76.5)
    if legacy:
        options['extra'] = extra
    else:
        schedule = plan(mode,page)
        def until(_extra,_region,_phase,_boundary,stop,_pressure):
            return (row for row in schedule if row[0]<stop)
        options.update(schedule=until,cpu=(6,6),bus=512)
    with patch.object(concurrency,'heappop',trace.observe_pop), patch.object(concurrency,'heappush',trace.observe_push):
        result = concurrency.run(**options)
    return trace.finish(result)


def historical(pins):
    costs = receipt('cost',pins)['transport']['rows']
    streams = receipt('streams',pins)
    replay = {}
    for q in (0,128,256,320,384):
        r = single('G512',64,q)
        require([r[k] for k in FIELDS]==costs[f'110-512-0-{q}'],'single archive')
        replay[f'single-{q}'] = r
    for extra,q,delay in ((0,0,0),(512,0,0),(0,320,0),(512,0,11),(512,0,12),(512,0,13)):
        r = pair('G512',64,2,q,1000*delay,'skew',True,extra)
        cold = streams['stagger'][str(delay)] if delay else streams['delivery'][f'76.5-{q}-{extra}']
        require(r['both']==cold['both_MiB_s'] and r['jumps']==cold['jumps']
                and r['KiB']==cold['by_reader_member_KiB']
                and sum(map(sum,r['commands']))==cold['commands'],'two archive')
        replay[f'dual-{extra}-{q}-{delay}'] = r
    return replay


def report():
    pins = {}
    hist = historical(pins)
    data = {}
    for page in (32,64):
        for mode,kib in MODES.items():
            singletons = {q:single(mode,page,q) for q in (0,128,256,320,384)}
            pairs = {}
            for ports,q in GEOMETRIES:
                for t in (0,11000,12000,13000,60000,480000,500000):
                    pattern = 'short' if t>=60000 else 'skew'
                    r = pair(mode,page,ports,q,t,pattern)
                    if t in (12000,60000,480000):
                        cmp = trial(mode,kib,page,ports,q,pattern,t)
                        require([r['both'],r['first_ms'][1],sum(r['jumps'])]==[cmp[0],cmp[3],cmp[5]],'peer clock')
                    pairs[f'{ports}-{q}-{pattern}-{t}'] = r
            pairs['2-0-skew-0'] = pair(mode,page,2,0,0,'skew')
            data[f'p{page}-{mode}'] = dict(single=singletons,pair=pairs)
    return dict(pins=pins,read04b=hist,profiles=data)


if __name__ == '__main__':
    print(json.dumps(report(),sort_keys=True,separators=(',',':'),allow_nan=False))
