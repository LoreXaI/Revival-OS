# SPDX-License-Identifier: GPL-3.0-or-later
"""Three directional policies trained on paired synthetic actions only."""
from collections import deque
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys
from sim07c.half import limits
from .loop import FRAME, MIB, MSS, MS, WRITE, T0, T1, K, run, check, quant, align
from .__main__ import REF, PAIRS, RESERVE, costs

ACTIONS = {
    # local receiver cap KiB, local sender ceiling MiB/s
    'rx': [(0,0),(64,0),(128,0)],
    'tx': [(0,0),(0,64),(0,96)],
    'both': [(0,0),(64,0),(128,0),(0,64),(0,96),(64,96),(128,96)],
}
HZ = 10*MS
STEP_COST = 2304000  # hypothetical TX process ns/MiB


@lru_cache(None)
def segmentation(rtt_us, rate):
    return min(20,limits(MSS,512*K,cwnd=512,rate_Bps=rate,rtt_us=rtt_us)['auto_segments'])


class Transmitter:
    """One local sender. Queue ends at descriptor retirement, not cumulative ACK."""
    def __init__(self, case, enabled, timer, ceiling, stage):
        self.case, self.timer, self.ceiling, self.stage = case,timer,ceiling,stage
        self.dose = case.dose if enabled else 0
        self.cwnd = 512*MSS if case.warm else (4 if stage == 'opening' and ceiling else 10)*MSS
        self.queue = deque()
        self.pending = deque()
        self.stamp = self.deadline = self.arm_count = 0
        self.submitted = self.acked = self.packets = self.finish = self.held = 0
        self.at_change = self.at_end = None
        self.marks = [0]
        self.paced = False
        self.turn = True
        self.extra_ns = 0
        self.active_after = 0
        self.recalc = None

    def advance(self,t,flows):
        if self.at_change is None and t >= T0:
            # One designated receiver. No scan. Inputs available before action.
            self.at_change = [flows[0].queued()//K if flows else 0,
                              flows[0].read//K if flows else 0,
                              (self.submitted-self.acked)//K]
        if self.at_end is None and t >= T1:
            self.at_end = self.dose-self.acked
        while self.queue and self.queue[0][0] <= t:
            _,width = self.queue.popleft()
            self.held -= width
        while self.pending and self.pending[0][0] <= t:
            _,width = self.pending.popleft()
            self.acked += width
            self.cwnd = min(512*MSS,self.cwnd+width)
            if self.paced and t >= self.stop() and self.recalc is None:
                self.recalc = t

    def stop(self):
        if self.stage == 'request':
            return 5*MS
        return T0+5*MS if self.case.stale else T1

    def rate(self,t):
        start = 0 if self.stage == 'request' else T0
        active = self.stage != 'opening' and self.ceiling and start <= t < self.stop()
        if active:
            self.paced = True
        # Removing SO_MAX_PACING_RATE does not restore SK_PACING_NONE.
        if self.paced and (active or self.recalc is None):
            return self.ceiling*MIB
        return 2*125000000  # optimistic native recovery at next ACK

    def ready(self,t,flows):
        if self.submitted == self.dose or T0 <= t < T0+self.case.pause_ms*MS:
            return False
        if flows and not self.turn and flows[0].next > flows[0].read:
            self.turn = True
            return False
        rate = self.rate(t)
        if t < self.deadline:
            return False
        if self.paced and t < self.stamp:
            # Compare ideal hrtimer with tick-only expiry, no alternative wake.
            phase = self.case.phase_us*1000
            self.deadline = self.stamp if self.timer == 'HR' else align(self.stamp+phase,HZ)-phase
            self.extra_ns += self.deadline-self.stamp
            self.arm_count += 1
            return False
        space = min(self.cwnd,512*K) - self.submitted + self.acked
        tso = segmentation(2*self.case.delay_us,rate)*MSS
        threshold = max(2*(tso+512), rate>>10)
        if not self.paced:
            threshold = min(1*MIB,threshold)
        # 2 descriptors/segment, one slot reserved. Coarse TSQ by payload.
        width = min(tso,max(0,space)//MSS*MSS,max(0,self.cwnd//(2*MSS))*MSS,
                    self.dose-self.submitted)
        if width <= 0 or self.held >= threshold or self.held+width > 255*MSS:
            return False
        self.turn = False
        self.offer = width
        extra = self.case.slow + (self.case.read_extra if T0 <= t < T1 else 0)
        self.cpu_ns = 3000 + width*STEP_COST//MIB + width*extra//K
        return True

    def submit(self,t,width):
        rate = self.rate(t)
        segs = (width+MSS-1)//MSS
        self.packets += segs
        self.submitted += width
        self.held += width
        if self.paced and self.packets >= 10:
            interval = 1_000_000_000*width//rate
            rebate = min(interval//2,max(0,t-self.stamp))
            self.stamp = max(t,self.stamp)+interval-rebate
            self.active_after += int(t >= self.stop())
        self.finish = max(t,self.finish)+segs*FRAME
        self.queue.append((self.finish,width))
        arrival = self.finish+self.case.delay_us*1000
        # Negative controls delay in-order progress, no attribution to RTO.
        if self.case.holes and self.submitted-width <= 1800*MSS < self.submitted:
            arrival += 20*MS
        if self.case.reordered and self.submitted-width <= 900*MSS < self.submitted:
            arrival += 20*FRAME
        arrival = max(self.marks[-1],arrival)
        while len(self.marks)*WRITE <= self.submitted:
            self.marks.append(arrival)
        ack = arrival+self.case.delay_us*1000
        if T0 <= ack < T0+self.case.ack_hold_us*1000:
            ack = T0+self.case.ack_hold_us*1000
        self.pending.append((ack,width))

    def done(self):
        return self.acked == self.dose and not self.held

    def result(self):
        check(self.done() and self.submitted==self.dose and len(self.marks)-1==self.dose//WRITE,
              'TX drain')
        gaps = [b-a for a,b in zip(self.marks,self.marks[1:])]
        return dict(tx_ns=self.marks[-1],tx_p99_ns=quant(gaps,99),tx_first_mib_ns=self.marks[16],
                    timer_arms=self.arm_count,rounding_ns=self.extra_ns,
                    post_release_pacing_sites=self.active_after,pacing_assumed_retained=self.paced,
                    unacked_or_unsent_at_55ms=self.at_end)


def trial(c, direction, timer, stage, action, prices):
    has_rx, has_tx = direction != 'tx', direction != 'rx'
    rx, tx = action
    case = replace(c, warm=(stage!='opening'), flows=c.flows if has_rx else 0)
    sender = Transmitter(case,has_tx,timer,tx,stage)
    policy = REF
    if rx:
        policy = ('I',8) if stage == 'opening' else ('request' if stage == 'request' else 'C2',rx)
    r = run(case,policy,prices,tx=sender)
    out = {k:r[k] for k in ('sensitive_p99_ns','sensitive_max_ns','horizon_ns','cpu_ns','drops')}
    if has_rx:
        out.update(rx_ns=r['done_ns'],rx_p99_ns=r['reader_p99_ns'],
                   rx_first_mib_ns=max(f['first_MiB_ns'] for f in r['flow']))
    if has_tx:
        out.update(sender.result())
    return dict(out,x=sender.at_change)


def compare(ref, r):
    # A/A is the numerical sensitivity of two phase shifts.
    fields = ['sensitive_p99_ns','sensitive_max_ns','horizon_ns']
    for d in ('rx','tx'):
        if d+'_ns' in ref[0]:
            fields += [d+'_ns',d+'_p99_ns']
    eps = {k:max(2*FRAME, abs(ref[0][k]-ref[1][k])) for k in fields}
    protected = all(b[k] <= a[k]+eps[k] for a,b in zip(ref,r) for k in fields)
    if not protected or any(b['drops'] > a['drops'] for a,b in zip(ref,r)):
        return -100
    return int(all(b['sensitive_p99_ns'] < a['sensitive_p99_ns']-eps['sensitive_p99_ns']
                   for a,b in zip(ref,r)))


def train(rows):
    # One row per whole scenario, one independent action per branch.
    # Split only if both phases stay on the same side of each threshold.
    def leaf(block):
        values = [sum(col) for col in zip(*(d['scores'] for d in block))]
        return max(values), values.index(max(values))
    score, base = leaf(rows)
    best = dict(score=score, fixed=base, leaves=[base])
    for j in range(3):
        for boundary in sorted({d['x'][0][j] for d in rows}):
            low = [d for d in rows if max(x[j] for x in d['x']) <= boundary]
            high = [d for d in rows if min(x[j] for x in d['x']) > boundary]
            if min(len(low),len(high)) < 2 or len(low)+len(high) != len(rows):
                continue
            a, left = leaf(low)
            b, right = leaf(high)
            if a+b > best['score']:
                best = dict(score=a+b, fixed=base, feature=j, threshold=boundary, leaves=[left,right])
    return best


def predict(tree,x):
    if len(tree['leaves'])==1:
        return tree['leaves'][0]
    return tree['leaves'][int(x[tree['feature']] > tree['threshold'])]


def learn(direction,timer,prices):
    actions = ACTIONS[direction]
    report = dict(actions=actions)
    data = {}
    startup = dict(opening=[],request=[])
    for case in [*PAIRS,*RESERVE]:
        phases = [replace(case,phase_us=p) for p in (0,193)]
        def pair(stage, action):
            return [trial(c,direction,timer,stage,action,prices) for c in phases]
        all_arms = [pair('steady',a) for a in actions]
        ref = all_arms[0]
        x = [r['x'] for r in ref]
        check(all([r['x'] for r in arm]==x for arm in all_arms), 'pre-action contamination')
        row = dict(x=x,scores=[compare(ref,a) for a in all_arms],arms=all_arms)
        # Compare single startup constants, separately from steady-state training.
        for stage in startup:
            arm = actions[-1]
            baseline = pair('opening',(0,0)) if stage == 'opening' else ref
            tested = pair(stage,arm)
            score = compare(baseline,tested)
            row[stage] = dict(ref=baseline,candidate=tested,score=score)
            startup[stage].append(score)
        data[case.name] = row
    development = [data[c.name] for c in PAIRS]
    model = train(development)
    manual = next(j for j,(r,t) in enumerate(actions)
                  if r == (0 if direction=='tx' else 64) and t == (0 if direction=='rx' else 96))
    report.update(tree=model, manual=manual)
    for name,cases in [('train',PAIRS),('held',RESERVE)]:
        rows = [data[c.name] for c in cases]
        scores = []
        for row in rows:
            selected = [row['arms'][predict(model,x)][i] for i,x in enumerate(row['x'])]
            scores.append(compare(row['arms'][0],selected))
        report[name] = dict(scores_by_action=[list(col) for col in zip(*(d['scores'] for d in rows))],
                            tree=scores, opening=[d['opening']['score'] for d in rows],
                            request=[d['request']['score'] for d in rows])
    example = data['regular']['arms']
    report['regular_phase0'] = [{k:v for k,v in a[0].items() if k in
        ('sensitive_p99_ns','rx_ns','tx_ns','timer_arms','rounding_ns','post_release_pacing_sites')}
        for a in example]
    return report,data


def main():
    out = Path(sys.argv[1])
    out.mkdir()
    prices = costs()[0]
    report = dict(train_names=[c.name for c in PAIRS],held_names=[c.name for c in RESERVE])
    for d in ACTIONS:
        for clock in (['shared'] if d=='rx' else ['HZ100','HR']):
            key = d+'_'+clock
            report[key], data = learn(d,clock,prices)
            (out/(key+'.json')).write_text(json.dumps(data,sort_keys=True,separators=(',',':'))+'\n')
            print(key,report[key]['tree'],report[key]['held']['tree'],flush=True)
    report['traces'] = {p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob('*.json'))}
    raw = json.dumps(report,sort_keys=True,separators=(',',':'))+'\n'
    (out/'learning.json').write_text(raw)
    print(sha256(raw.encode()).hexdigest())


if __name__ == '__main__':
    main()
