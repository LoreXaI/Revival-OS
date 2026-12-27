# SPDX-License-Identifier: GPL-3.0-or-later
"""Only missing dynamic evidence. Shared CPU, no NAS or new static factorial."""
from collections import Counter
from functools import partial
from pathlib import Path
import json

from . import f6_factor as sim, segmentation
from .f5_84.freeze import pack, digest
from .f6_ablation import PIN
from .f6_oracle90 import LEGACY
from .sustained import require

# Static policies follow 89. All adaptive controls have NAPI rearm fixed at 1.
STATIC = ('100/100','111/111','110/110','101/101','101/110','110/101')
SIGNALS = ('local','joint','stock')
RULES = SIGNALS + ('hysteresis','batch','batch_stock')
TOLLS = (0,10,40)  # ns, sensitivity only per block incl. bookkeeping


def estimate(level, rx, tx):
    """Blind proxy assumes every consume is eligible. No access to price or q."""
    for _ in range(tx):
        level = 32 if level == 63 else level + 1
    for _ in range(rx):
        level = (level or 16) - 1
    return level


def choose(kind, level, demand, active, hysteresis):
    # TX reclaim has at most 16 descriptors. Equality at 64 triggers a drain.
    # RX demand is bounded by the current holes and the remaining refill credit.
    reserve = 8 if hysteresis and not active else 0
    return level >= demand+reserve if kind=='rx' else level+16+reserve < 64


class Controller:
    def __init__(self, policy, toll):
        self.policy, self.toll = policy, toll
        self.local = Counter()
        self.joint = self.carry = 0
        self.bits = {}
        self.stats = Counter()

    def begin(self, port, kind, need, count):
        readings = dict(local=self.local[port],joint=self.joint,stock=count)
        if self.policy in STATIC:
            return None,readings
        if kind=='tx' and self.policy in ('batch','batch_stock'):
            return True,readings  # fixed TX, no runtime choice
        key = (port,kind)
        previous = self.bits.get(key,False)
        level = readings.get(self.policy, count)
        active = choose(kind,level,need,previous,self.policy=='hysteresis')
        # A bulk of 16 at 320 ns breaks even after five uses at 65 ns.
        # Test that fixed threshold across ALL prices, including adverse.
        if self.policy in ('batch','batch_stock'):
            active = (need>=5 or
                      (self.policy=='batch_stock' and level>=need))
        self.stats['decisions'] += 1
        self.stats['switches'] += int(previous!=active)
        self.bits[key] = active
        self.stats[kind+'_on'] += int(active)
        return active,readings

    def observe(self, port, kind, need, readings, active, count, actual):
        # Only the reference uses the probes for evaluation. Never feed their
        # labels back to the controller. TX target is at least one drain in
        # this reclaim, including zero-work reclaims as negatives.
        if self.policy=='111/111':
            self.stats[kind+'_blocks'] += 1
            self.stats[kind+'_events'] += int(actual)
            if kind=='rx' and not count:
                self.stats['empty'] += 1
                self.stats['empty_bulk'] += int(actual)
            for name,value in readings.items():
                predicts = value < need if kind=='rx' else value+16 >= 64
                prefix = name+'_'+kind+'_'
                self.stats[prefix+'abs'] += abs(value-count)
                self.stats[prefix+'wrong'] += int(value!=count)
                self.stats[prefix+('tp' if actual else 'fp')] += int(predicts)
        if active:
            rx,tx = (need,0) if kind=='rx' else (0,need)
            self.local[port] = estimate(self.local[port],rx,tx)
            self.joint = estimate(self.joint,rx,tx)


class Controlled(sim.Device):
    """R1 decision at refill entry, TX at lock, never uses future retirement."""
    def __init__(self,*args,control):
        super().__init__(*args)
        self.control = control
        self.open_tx = None

    def start(self,kind,need):
        snapshot = len(self.heads.q)
        action, readings = self.control.begin(self.name,kind,need,snapshot)
        bit = 1 if kind=='rx' else 2
        if action is not None:
            self.mode = self.mode[:bit]+str(int(action))+self.mode[bit+1:]
        event = 'fills' if kind=='rx' else 'drains'
        return (readings,self.mode[bit]=='1',snapshot,self.heads.stats[event])

    def finish(self,kind,need,edge):
        readings,active,count,old = edge
        event = 'fills' if kind=='rx' else 'drains'
        self.control.observe(self.name,kind,need,readings,active,count,
                             self.heads.stats[event]>old)

    def phase_cost(self,phase,units,nominal):
        if self.open_tx is not None and phase!='tx_desc':
            self.finish('tx',0,self.open_tx)
            self.open_tx = None
        if phase=='tx_lock':
            self.open_tx = self.start('tx',0)
            if self.control.policy not in ('batch','batch_stock'):
                nominal += self.control.toll
        elif phase=='refill_attempt':
            self.edge_rx = self.start('rx',units)
            nominal += self.control.toll
        elif phase=='tx_desc':
            retired = self.heads.stats[self.name+'_retired']
        ns = super().phase_cost(phase,units,nominal)
        if phase=='tx_desc':
            self.finish('tx',self.heads.stats[self.name+'_retired']-retired,self.open_tx)
            self.open_tx = None
        if phase=='refill_publish':
            self.finish('rx',units,self.edge_rx)
        return ns


def episode(item):
    revision,family,price,steps,policy,toll = item
    ctl = Controller(policy,toll)
    arms = (policy if policy in STATIC else '100/100').split('/')
    costs = []
    for pos,(case,ref) in enumerate(steps):
        if pos==2:
            # Stress: other consumers have exhausted the stock in the gap.
            # No signal to the counter estimators. Not a real memory OOM.
            ctl.carry = 0
        case = list(case)
        case[4] = ctl.carry
        result = sim.run(case,arms,device_cls=partial(Controlled,control=ctl))
        cache = Counter(result['cache'])
        ctl.carry += (cache['pushed']+16*cache['fills']-32*cache['drains']-cache['popped'])
        require(0<=ctl.carry<64,'stock')
        row = [result[k] for k in ('busy_ns','peer_p95_ns','peer_max_ns','end_ns')]
        for v in result['ports'].values():
            require(not v['lost_B'] and not v['rx_drops'] and v['delivered_B']==524288
                    and v['tx_peak_desc']<segmentation.STOP,'invalid dynamic arm')
            row.extend([v['data_p95_ns'],v['max_data_gap_ns']])
        if pos in (0,2) and policy in STATIC:
            require(row==ref[policy],'static replay drift')
        costs.append(row)
    return dict(revision=revision,family=family,price=price,policy=policy,
                toll=toll,cost=costs,events=dict(ctl.stats))


def jobs(revision,blocks):
    grid = {}
    for block in blocks:
        case = block['case']
        flows,rate,phase,price = case[:4]
        key = (tuple('-'.join(f) for f in flows),rate,phase,price)
        # First occurrence is the base factorial, not the uncertainty tail.
        grid.setdefault(key,(case,{k:block['rows'][k]['cost'] for k in STATIC}))
    require(len(grid)==280,'factorial')
    for (family,rate,phase,price) in grid:
        if (rate,phase)!=(2,0):
            continue
        steps = [grid[family,2,0,price], grid[family,32,0,price],
                 grid[family[::-1],32,1,price], grid[family[::-1],2,1,price]]
        for policy in STATIC+RULES:
            for toll in ((0,) if policy in STATIC else TOLLS):
                yield revision,family,price,steps,policy,toll


def read_grid(folder):
    old = (folder/'legacy.json').read_bytes()
    new = (folder/'cells.json').read_bytes()
    require(digest(old)==LEGACY and digest(new)==PIN,'frozen input')
    allrows = json.loads(new)
    return json.loads(old),allrows[:364],allrows[364:]


def simulate(folder,target,jobs_count):
    from multiprocessing import get_context
    old,new,_ = read_grid(folder)
    tasks = list(jobs('before',old))+list(jobs('after',new))
    with get_context('spawn').Pool(jobs_count) as pool:
        out = pool.map(episode,tasks,chunksize=4)
    with target.open('xb') as f:
        f.write(pack(out))


if __name__=='__main__':
    import sys
    simulate(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]))
