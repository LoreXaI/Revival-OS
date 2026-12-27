# SPDX-License-Identifier: GPL-3.0-or-later
"""F6 pre-hardware screen. Paired, deterministic, no physical access or fit."""
from collections import Counter, deque
from dataclasses import replace
from functools import partial
from hashlib import sha256
from itertools import product
from types import SimpleNamespace

from . import ports, f6_protocols, f6_cal89
from .f5_84 import ethernet as f5
from .f5_84.freeze import pack
from .sustained import MIB, require

WIDTH, TX_TRIGGER, RX_TRIGGER = f6_cal89.proxies()
MODES = tuple(format(i, '03b') for i in range(8))
# Alternative deviations from nominal ns per operation, not measured prices.
# RX use, TX eligible release, bulk refill (16), bulk drain (32), eligible every n.
PRICES = {'neutral':(0,0,0,0,1), 'benefit':(-65,-45,320,480,1),
          'sparse':(-65,-45,320,480,4), 'adverse':(10,15,480,800,4),
          'no_tx':(-65,0,320,480,0)}
# Service envelopes, per-flow application batch KiB and synthetic CPU ns/B.
# No cycle estimates from user-mode QEMU. Peer applications are sensitivity cases.
SERVICE = {'HTTP':(256,1), 'HTTPS':(16,6), 'DLNA':(256,1), 'SFTP':(32,6),
           'NFSv3':(64,2), 'SMB3-S1':(1024,4), 'SMB3-clear':(64,3),
           'rTorrent':(16,3), 'aMule':(64,4)}
BASE = 'ae9b216535bac9185c75f1d1230e66c6ba1bb799'
MATRIX = '740a6b353096d656260b0993f61f5b2766d5e1efe2a2cec8969a2ea2201244a5'


class Heads:
    """One per-CPU stack, provenance only for heads returned to it during this run."""
    def __init__(self, price, initial):
        self.q = [None]*initial
        self.price = PRICES[price]
        self.stats = Counter()

    def move(self, port, mode, freed, refill):
        rx, tx, fill, drain, every = self.price
        delta = 0
        for _ in range(freed):
            self.stats[port+'_retired'] += 1
            if mode[2]=='1' and every and self.stats[port+'_retired'] % every == 0:
                self.q.append(port)
                self.stats['pushed'] += 1
                delta += tx
                if len(self.q)==64:
                    del self.q[32:]
                    self.stats['drains'] += 1
                    delta += drain
        if mode[1]=='1':
            for _ in range(refill):
                if not self.q:
                    self.q.extend([None]*16)
                    self.stats['fills'] += 1
                    delta += fill
                origin = self.q.pop()
                self.stats['popped'] += 1
                if origin:
                    self.stats[origin+'>'+port] += 1
                delta += rx
        return delta


class Device(f5._Port):
    def enqueue(self, chunk, count):
        # One SKB per submission. A TX descriptor is not a recyclable head.
        self.pending.extend([0]*(count-1)+[1])
        super().enqueue(chunk, count)

    def poll(self):
        self.first_fault = dict(conditional=self.mode[0]=='1')
        return super().poll()

    def phase_cost(self, phase, units, nominal):
        if phase=='complete_request' and self.inject and not self.mac.missed:
            self.mac._schedule()
            self.inject = False
        if phase=='tx_desc':
            done = sum(self.pending.popleft() for _ in range(units))
            nominal += self.heads.move(self.name, self.mode, done, 0)
        elif phase=='refill_publish':
            nominal += self.heads.move(self.name, self.mode, 0, units)
        require(nominal>=0,'negative service')
        return nominal


def run(case, modes, *, device_cls=Device):
    """Fixed 8 writes per active port. A timed job samples a peer service."""
    require(len(modes)==2 and all(m in MODES for m in modes),'GE masks')
    flows, rate, skew, price, initial, missed, hold, width, compressed = case
    p = replace(f5.BASE, skb_segments=width)
    clock = ports.Timeline()
    clock.memory = ports.Memory(clock, p.bus_MiB_s)
    clock.storage = SimpleNamespace(queues=(),media_active=0)
    bank = ports._Bank(clock,p)
    heads = Heads(price, initial)
    devices, response = {}, []
    period = ports.SECOND//(rate*16)
    horizon = 8*period

    def peer(t):
        # 25 us job released periodically. No inference about a real daemon.
        clock.submit('peer','task',lambda:ports.Slice(25_000,0,lambda:response.append(clock.now-t)))
    for i in range(32):
        t = i*horizon//32 + (period//8 if skew else 0)
        clock.at(t,'peer.release',partial(peer,t))
    if hold:
        clock.submit('hold','task',lambda:ports.Slice(hold,hold,lambda:None))
    for j,flow in enumerate(flows):
        if not flow:
            continue
        service, direction = flow
        kib, cost = SERVICE[service]
        name = f'GE{j}'
        dev = devices[name] = device_cls(bank,name,direction,rate,replace(p,app_ns_B=cost))
        dev.mode,dev.pending,dev.heads,dev.inject = modes[j],deque(),heads,missed
        # Compression sensitivity only. #2 RX descriptors include control,
        # #6 xmit includes control. Neither is an observed ACK ratio.
        if compressed:
            dev.p = replace(dev.p,ack_every=TX_TRIGGER if direction=='tx' else RX_TRIGGER)
        dev.cap,dev.groups = 16,Counter()
        # Subdivide short service records. Larger batches release successive
        # 64 KiB writes together, limited to two writes by the finite ring.
        chunk = min(kib,64)*1024
        group = min(2,max(1,kib//64))
        for k in range(512//kib if kib<64 else 8):
            t = k//group*group*period*chunk//f5.WRITE + j*skew*period//2
            clock.at(t,'write',partial(dev.offer,chunk))
    clock.snapshot = lambda:{key:d.snapshot_port() for key,d in devices.items()}
    clock.pending_detail = lambda:dict(ports=clock.snapshot())
    clock.run(horizon)
    require(not (bank.active or bank.pending or bank.busy or bank.raw or bank.visible)
            and len(response)==32,'incomplete')
    ends = {}
    for key,dev in devices.items():
        end = dev.result(clock.pending_at_end['ports'][key])['drained']
        require(not dev.pending and end['tx_skb']==heads.stats[key+'_retired'],'head balance')
        require(end['delivered_B']+end['lost_B']==MIB//2,'payload')
        ends[key] = {k:end[k] for k in ('irq','polls','tx_skb','rx_desc','rx_drops',
                    'data_p95_ns','max_data_gap_ns','lost_B','delivered_B','tx_peak_desc')}
        ends[key]['denied'] = sum(d['result'] is False for d in dev.decisions)
        ends[key]['skips'] = sum(d['result'] is False and d['write_ns'] is None for d in dev.decisions)
    c = heads.stats
    require(initial+c['pushed']+16*c['fills']-32*c['drains']-c['popped']==len(heads.q),'cache')
    return dict(ports=ends,busy_ns=clock.snapshot_times()['cpu_busy_ns'],
                peer_p95_ns=ports.percentile(response),peer_max_ns=max(response),
                end_ns=clock.now,cache=dict(c))


def scenarios():
    """Distinct ports, peer/cable identity preserved. RAM and one synthetic hold."""
    nt, nr = ('NFSv3','tx'),('NFSv3','rx')
    st = ('SMB3-S1','tx')
    # Matched directions first. Contradictions include ACK-rich and no eligible TX.
    pairs = [(nt,nr),(nr,nt),(nr,nr),(nt,nt), (('HTTP','tx'),nr),
             (st,('HTTPS','tx')),(('DLNA','tx'),('aMule','rx')),
             (('rTorrent','tx'),('SFTP','rx')),(('SMB3-clear','tx'),nr)]
    # Keep each client and cable fixed, exchange service roles only in simulation.
    pairs += [pair[::-1] for pair in pairs if pair[::-1] not in pairs]
    for flows in pairs:
        for rate in (2,32):
            for skew in (0,1):
                for price in PRICES:
                    yield flows,rate,skew,price,0,False,0,WIDTH,True
        # Independently change one axis around a favourable 2 x 32 offer.
        for initial,missed,hold,width in ((32,False,0,18),(0,True,0,18),
                                          (0,False,1000000,18),(0,False,0,8)):
            yield flows,32,0,'benefit',initial,missed,hold,width,True
        yield flows,32,0,'benefit',0,False,0,WIDTH,False
        yield flows,32,0,'neutral',0,True,0,WIDTH,True
    for port,flow,rate in product((0,1),(nt,nr),(2,4,32)):
        for price in PRICES:
            yield ((None,flow) if port else (flow,None)),rate,0,price,0,False,0,WIDTH,True


def frontier(rows):
    # Minimize each coordinate. Equal alternatives stay tied.
    return sorted(k for k,a in rows.items()
                  if not any(a!=b and all(y<=x for x,y in zip(a,b,strict=True))
                             for b in rows.values()))


def evaluate(case):
    from .segmentation import STOP
    keys = [MODES if flow else ('000',) for flow in case[0]]
    out = {}
    for pair in product(*keys):
        obs = run(case,pair)
        ends = obs['ports'].values()
        valid = all(not v['lost_B'] and not v['rx_drops'] and v['tx_peak_desc']<STOP for v in ends)
        obj = [obs['busy_ns'],obs['peer_p95_ns'],obs['peer_max_ns'],obs['end_ns']]
        for v in ends:
            obj.extend([v['data_p95_ns'],v['max_data_gap_ns']])
        c = obs['cache']
        out['/'.join(pair)] = dict(ok=valid,cost=obj,
            cross=[c.get('GE0>GE1',0),c.get('GE1>GE0',0)],
            skipped=[v['skips'] for v in ends])
    valid = {k:v['cost'] for k,v in out.items() if v['ok']}
    comparable = len(valid)==len(out)
    return dict(case=case,rows=out,front=frontier(valid) if comparable else [],matched=comparable)


def reduce(blocks):
    counts, interactions = {}, []
    ref_key = '000/000'
    for b in blocks:
        if not b['matched']:
            continue
        ref = b['rows'][ref_key]['cost']
        flows,rate,skew,price,*_ = b['case']
        if all(flows) and flows[0][1]!=flows[1][1]:
            a,c = ('001/000','000/010') if flows[0][1]=='tx' else ('010/000','000/001')
            both = a[:3]+c[3:]
            # Absolute difference of differences. Shared resource interference
            # can exist even with no exchange of heads.
            rows = b['rows']
            effect = [x-y-z+r for x,y,z,r in zip(rows[both]['cost'],rows[a]['cost'],
                                                  rows[c]['cost'],ref,strict=True)]
            interactions.append(dict(case=b['case'],pair=both,
                cross=rows[both]['cross'],cpu_ns=effect[0],peer_p95_ns=effect[1]))
        category = 'dual' if all(flows) else 'isolated-'+str(int(not flows[0]))
        for key,row in b['rows'].items():
            score = counts.setdefault(category,{}).setdefault(key,Counter())
            diff = [x-y for x,y in zip(row['cost'],ref,strict=True)]
            score['cases'] += 1
            score['pareto'] += key in b['front']
            score['dominates'] += max(diff)<=0 and min(diff)<0
            score['ties'] += not any(diff)
            score['regresses'] += max(diff)>0
            score['worst_cpu_ns'] = max(score['worst_cpu_ns'],diff[0])
            score['worst_peer_ns'] = max(score['worst_peer_ns'],diff[2])
            score['worst_port_ns'] = max(score['worst_port_ns'],*diff[4:])
            score['cross_nonzero'] += bool(sum(row['cross']))
    return dict(schema='eth06-factor-89-v1',base=BASE,fit_allowed=False,physical=False,
        scenarios=len(blocks),cells=sum(len(b['rows']) for b in blocks),
        unmatched=[i for i,b in enumerate(blocks) if not b['matched']],
        prices=PRICES,profiles=SERVICE,proxies=f6_cal89.proxies(),summary=counts,interactions=interactions,
        columns=['cpu_ns','peer_p95_ns','peer_max_ns','horizon_with_drain_ns',
                 'for each active interface GE0 then GE1: p95_ns, max_gap_ns'],
        axes=['flows GE0 GE1','offered MiB/s each','phase half','cost','initial heads',
              'force one missed per port','hold_ns','TSO cap','trigger proxies vs ACK every two'],
        matrix_sha256=sha256(pack(blocks)).hexdigest(),
        source_matrix=MATRIX,fronts=[dict(case=b['case'],modes=b['front']) for b in blocks])


if __name__=='__main__':
    import sys
    from multiprocessing import get_context
    from pathlib import Path
    dest = Path(sys.argv[1])
    require(sha256(f6_protocols.design_csv()).hexdigest()==MATRIX,'88 drift')
    with get_context('spawn').Pool(int(sys.argv[2])) as pool:
        blocks = pool.map(evaluate,scenarios(),chunksize=1)
    results = reduce(blocks)
    for name,value in [('cells',blocks),('pareto',results)]:
        with (dest/(name+'.json')).open('xb') as f:
            f.write(pack(value))
    print(results['cells'],results['matrix_sha256'],len(results['unmatched']))
