# SPDX-License-Identifier: GPL-3.0-or-later
"""Single-core work admission. Replay against the unchanged 02B receiver."""
from dataclasses import dataclass
from ..overload.recovery import Load, Receiver
from ..model.loop import T0, T1, check, quant


@dataclass(frozen=True)
class Case(Load):
    service: str = 'stopped'
    action: str = 'now'
    overhead_us: int = 0
    skip_jobs: int = 0          # eligibility starts at a later release
    stall_us: int = 0           # independent one-off RX exclusion during pause
    lead_us: int = 0            # positive = before release, idealized signal


class Socket(Receiver):
    def requested(self,t):
        if self.policy=='timed':
            return T0+1000*(self.case.phase_us-self.case.lead_us)<=t<T1
        return super().requested(t)


class Work:
    """Optional CPU work only. Due dates are external. No delay of mandatory work."""
    def __init__(self,c):
        self.c=c
        check(c.service in ('stopped','partial','normal','pause'),'service')
        check(c.action in ('now','split','defer','always'),'action')
        self.period=c.period_us*1000
        self.due=list(range(T0+c.phase_us*1000,T1,self.period)) if c.block_us and c.service!='pause' else []
        self.pending=c.block_us*1000
        self.done=[]
        self.start=[]
        self.eligible=None
        self.turn=0
        self.decisions=self.overhead=self.used=0
        self.slice_left=0

    def complete(self,t,end):
        if end:
            self.done.append(t)
            self.pending=self.c.block_us*1000
            self.eligible=None
            self.turn=0
        elif not self.slice_left:
            self.turn=1

    def job(self,t,net,query,copy,backlog,available):
        i=len(self.done)
        if i==len(self.due) or t<self.due[i]:
            return
        c=self.c
        action='now' if i<c.skip_jobs else c.action
        if self.eligible is None:
            self.eligible=t
            if action in ('defer','always'):
                self.decisions+=1
                if action=='always' or any(f.queued() for f in backlog):
                    self.eligible+=400000
                if c.overhead_us:
                    self.overhead+=1000*c.overhead_us
                    return 'decision',1000*c.overhead_us
        if t<self.eligible:
            return
        if net and (c.service=='normal' or self.turn):
            return
        if self.turn and action=='split':
            if self.turn==1:
                self.turn=2
                if query:
                    return
            if self.turn==2:
                self.turn=3
                if copy:
                    return
        self.turn=0
        if not self.slice_left:
            if action=='split':
                self.slice_left=min(300000,self.pending)
                self.decisions+=1
                if c.overhead_us:
                    self.overhead+=1000*c.overhead_us
                    return 'decision',1000*c.overhead_us
            elif c.service=='partial':
                self.slice_left=min(c.block_us*500,self.pending)
            else:
                self.slice_left=self.pending
        if i==len(self.start):
            self.start.append(t)
        # With normal RX, leave a slot boundary at the next possible poll.
        n=min(self.slice_left,available) if c.service=="normal" else self.slice_left
        self.slice_left-=n
        self.pending-=n
        self.used+=n
        return 'work',n

    def metrics(self):
        check(len(self.done)==len(self.start)==len(self.due),'incomplete background')
        check(self.used==len(self.due)*self.c.block_us*1000,'background demand')
        lag=[t-a for t,a in zip(self.start,self.due)]
        waits=[t-a for t,a in zip(self.done,self.due)]
        return dict(start=self.start,end=self.done,release_ns=self.due,
                    max_wait_ns=max(lag,default=0),first_ns=waits[0] if waits else None,
                    max_ns=max(waits,default=0),p99_ns=quant(waits,99),
                    fair=max(waits+lag,default=0)<=self.period,
                    debt_jobs=sum(t>T1 for t in self.done),used_ns=self.used,
                    decisions=self.decisions,overhead_ns=self.overhead)
