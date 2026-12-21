# SPDX-License-Identifier: GPL-3.0-or-later
"""Controlled faults on the isolated link. All delays are host-clock targets."""
from collections import Counter
import struct
from eth06.sequence import analyse
from eth06.analysis import require


def simulated():
    """Unfitted C2 completion lags for one synthetic train, in original order."""
    from net_replay import _Capture, _schedule
    train = [dict(t_us=i*15625, direction='rx', length=1514 if j<45 else 442)
             for i in range(4) for j in range(46)]
    events = list(_schedule(train, True))
    m = _Capture().run(events, events[-1][0]+100_000_000)
    require(not m.clock.stopped and len(m.delays['rx'])==len(train), 'C2 train')
    return list(m.delays['rx'])


class Conditioner:
    def __init__(self, case):
        self.case = case
        self.mode = case.get('mode', 'native')
        require(self.mode in ('native','loss','hold','group','delay','c2'), 'mode')
        self.wire=case.get('wire_mbps',0)
        require(self.wire in (0,100), 'link pacing')
        self.period = case['size']*case['writes']
        self.held = 0
        self.drop = 0
        self.due = [0,0]
        self.base = None
        self.sample = simulated() if self.mode == 'c2' else []
        self.pending = 0
        self.acks = 0
        self.max_error = 0
        self.max_target = 0

    def when(self, ns, side, frame):
        if frame[12:14]!=b'\x08\x00' or frame[23]!=6:
            return ns
        offset = 14+(frame[14]&15)*4
        seq,ack,header,flags = struct.unpack_from('!IIBB', frame, offset+4)
        size = 14+int.from_bytes(frame[16:18],'big')-offset-(header>>4)*4
        requested = ns
        if side==self.case['source']:
            if flags&2:
                self.base = (seq+1) % (1<<32)
            if size and self.base is not None:
                end = (seq+size-self.base) % (1<<32)
                if self.wire:
                    requested=max(ns, self.due[side]) + (max(60,len(frame))+24)*8000//self.wire
                if self.mode=='loss' and not self.drop and end>=self.period*4:
                    self.drop = 1
                    return None
        elif flags==16 and size==0 and self.base is not None:
            edge = (ack-self.base) % (1<<32)
            if edge:
                if self.mode=='group':
                    requested = (ns//2_000_000+1)*2_000_000
                elif self.mode=='delay':
                    requested += 2_000_000
                elif self.mode=='hold' and not self.held and edge>=self.period*4:
                    self.held = edge
                    requested += 60000000
                elif self.sample:
                    requested += self.sample[self.acks%len(self.sample)]
                self.acks += 1
        self.due[side] = max(requested, self.due[side])
        self.max_target = max(self.max_target,self.due[side]-ns)
        return self.due[side]

    def metrics(self):
        return dict(held_from_B=self.held or None, dropped_frames=self.drop,
                    peak_requested_ns=self.max_target, max_release_late_ns=self.max_error,
                    simulated_samples=len(self.sample), pure_acks=self.acks)


def summary(case, frames, results):
    src = case['source']
    parsed = analyse(frames, case['size'])
    connection, = parsed['connections']
    data = connection['directions'][src]
    replies = connection['directions'][1-src]
    tx = results[src]
    require(data['unique_B']==case['size']*case['count']*case['writes'], 'coverage')
    require(data['origin']=='syn' and tx['mss_start']==tx['mss_end']==1448, 'MSS')
    sent = [e for e in data['events'] if e['payload_B']]
    overlap = [e for e in sent if e['repeated_B']]
    require(data['repeated_B']==tx['retrans_B'], 'repeated byte accounting')
    def hist(events):
        return dict(sorted(Counter(e['payload_B'] for e in events).items()))
    def quant(values):
        v = sorted(x for x in values if x is not None)
        return dict(n=len(v),p50=v[(len(v)-1)//2],p95=v[(len(v)*95-1)//100],maximum=v[-1]) if v else None
    return dict(data_frames=len(sent),payload_hist=hist(sent),unique_B=data['unique_B'],
                repeated_hist=hist(overlap),ends_on_write=data['ends_on_block'],
                dsack_packets=replies['dsack_packets'],advertised_mss=replies['mss'],
                ack_gap_ns=quant(e['ack_gap_ns'] for e in replies['events']),
                observation_to_ack_ns=quant(e['to_ack_ns'] for e in sent),
                overlap_sample=[{k:e[k] for k in ('seq','end','repeated_B','already_acked')}
                                for e in overlap[:5]])
