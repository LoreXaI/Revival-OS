# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-01 logical pages on the existing F6 shared CPU clock. Sensitivity only."""
from collections import Counter,deque
from functools import partial
from pathlib import Path
from . import f6_factor as sim, segmentation
from .f6_dynamic90 import read_grid
from .f6_ablation import KEYS
from .f5_84.freeze import pack
from .sustained import require
from devices.mac import RX_SIZE

# MEM-01 29214f1, model/pages.py and campaign.py. No page pool. The only
# external users are the two RX rings and the consumers of their descriptors.
PAGE, FRAG = 4096, 1568+((248+31)&~31)
BULK = 8*PAGE//FRAG
ALLOC, FREE = 460+8*95,90
MODES = ['000/000']+[k for k in KEYS if k[0]==k[4]=='1']
# order, start phase in fragments, release RX data after simulated consumption
CASES = {'poll':(3,0,False),'consume':(3,0,True),
         'offset':(3,8,True),'small':(0,0,True)}


class Pages:
    """Track logical references, excluding Linux pagecnt_bias, across ports."""
    def __init__(self,order,phase,late,priced=True):
        self.late,self.priced = late,priced
        self.n = (PAGE<<order)//FRAG
        self.charge = 460+95*(1<<order)
        self.refs = Counter()
        self.block,self.used = 0,0
        self.rings = [deque(),deque()]
        self.pending = [deque(),deque()]
        self.fresh = self.freed = self.reused = self.taken = self.dropped = 0
        # The earlier fragments of the first page were already freed.
        for _ in range(phase):
            self.put(self.take())
        for ring in self.rings:
            ring.extend(self.take() for _ in range(RX_SIZE))
        self.start_blocks = len(self.refs)
        self.peak = self.start_blocks
        self.fresh = self.freed = self.reused = self.taken = self.dropped = 0

    def take(self):
        if not self.block or self.used==self.n:
            if self.block and not self.refs[self.block]:
                self.reused += 1
            else:
                self.block += 1
                self.fresh += 1
            self.used = 0
        self.refs[self.block] += 1
        self.used += 1
        return self.block

    def put(self,idx):
        require(self.refs[idx]>0,'double return')
        self.refs[idx] -= 1
        if not self.refs[idx] and idx!=self.block:
            del self.refs[idx]
            self.freed += 1

    def charge_refill(self,i,units):
        first = self.fresh
        self.rings[i].extend(self.take() for _ in range(units))
        self.peak = max(self.peak,len(self.refs))
        # Remove the *same* smooth order-3 budget even on order-0 fallback.
        # Integer residual is carried, independent of turn boundaries.
        debit = ((self.taken+units)*ALLOC//BULK-self.taken*ALLOC//BULK)
        self.taken += units
        return (self.fresh-first)*self.charge-debit if self.priced else 0

    def receive(self,i,units,is_data):
        self.pending[i].extend(self.rings[i].popleft() for _ in range(units))
        debit = ((self.dropped+units)*FREE//BULK-self.dropped*FREE//BULK)
        self.dropped += units
        release = 0 if self.late and is_data else self.release(i,units)
        return release-debit if self.priced else 0

    def release(self,i,units):
        first = self.freed
        for _ in range(units):
            self.put(self.pending[i].popleft())
        return (self.freed-first)*FREE if self.priced else 0

    def finish(self):
        require(self.taken==self.dropped and not any(self.pending),'held fragments')
        require(all(len(r)==RX_SIZE for r in self.rings),'RX ring balance')
        require(self.refs==Counter(x for ring in self.rings for x in ring),'reference balance')
        require(len(self.refs)==self.start_blocks+self.fresh-self.freed,'page balance')
        return [self.taken,self.fresh,self.freed,self.reused,self.peak]


class Port(sim.Device):
    def __init__(self,*args,pages):
        super().__init__(*args)
        self.pages,self.i = pages,int(self.name[-1])

    def phase_cost(self,phase,units,nominal):
        if phase=='rx_frame':
            nominal += self.pages.receive(self.i,units,self.direction=='rx')
        if phase=='refill_attempt':
            nominal += self.pages.charge_refill(self.i,units)
        return super().phase_cost(phase,units,nominal)

    def consume(self,frames):
        super().consume(frames)
        if self.pages.late:
            tail = self.pages.release(self.i,len(frames))
            if tail:
                self.task('last_ref',tail,lambda:None)


def probe(case,mode,params,priced=True):
    pages = Pages(*params,priced=priced)
    res = sim.run(case,mode.split('/'),device_cls=partial(Port,pages=pages))
    cost = [res[k] for k in ('busy_ns','peer_p95_ns','peer_max_ns','end_ns')]
    for v in res['ports'].values():
        require(not v['lost_B'] and not v['rx_drops'] and v['delivered_B']==524288
                and v['tx_peak_desc']<segmentation.STOP,'invalid page trial')
        cost.extend([v['data_p95_ns'],v['max_data_gap_ns']])
    return cost,pages.finish()


def run(job):
    idx,case,profile = job
    # Keep both NAPI states explicit, including the forced MISSED controls.
    return dict(id=idx,profile=profile,results={
        mode:probe(case,mode,CASES[profile]) for mode in MODES})


def simulate(grid,path,jobs):
    from multiprocessing import get_context
    _,blocks,_ = read_grid(grid)
    todo = [(i,b['case'],profile) for i,b in enumerate(blocks,1) for profile in CASES]
    with get_context('spawn').Pool(jobs) as pool:
        result = pool.map(run,todo,chunksize=1)
    with path.open('xb') as f:
        f.write(pack(result))


if __name__=='__main__':
    import sys
    simulate(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]))
