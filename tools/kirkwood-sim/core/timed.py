"""SIM-05. Time advances between the observations and effects of a NAPI poll."""
from core.lab import Machine
from core.clock import Slice, Clock
from core.orion import Orion
from devices.timed_mac import poll_steps


class PhaseClock(Clock):
    def _request_dispatch(self):
        # Only a continuation of the current callback can outrun an arrival.
        # New jobs must still see all Orion bits settling at the same instant.
        if (self.cpu_priority == 0 and not self.current and self.ready and
                self.ready[0][2].name == "napi.step" and not self.dispatch_queued):
            self.dispatch_queued = True
            self.at(self.now,"dispatch",self._dispatch,priority=1,resource="cpu")
        else:
            super()._request_dispatch()


class TimedOrion(Orion):
    """The MAC mask may still be in flight. Only the MAC has a configurable tail."""
    def __init__(self, machine):
        super().__init__(machine.clock, machine.stats, machine.cost,
                         {11:machine.mac_irq, 9:machine.sata_irq})
        self.machine = machine
        self.request = False
        self.posted = 0
        self.version = 0

    def drive(self, bit, asserted):
        if bit != 11:
            return super().drive(bit, asserted)
        asserted = asserted and not self.posted
        if asserted == self.request:
            return
        self.request = asserted
        self.version += 1
        version = self.version
        if not asserted and self.machine.tail and self.raw & (1<<11):
            self.clock.at(self.clock.now+self.machine.tail, "mac.release",
                          lambda: Orion.drive(self,11,False), priority=35, resource="mac",
                          valid=lambda: self.version==version)
        else:
            super().drive(bit, asserted)

    def publish(self):
        self.posted += 1
        def visible():
            self.posted -= 1
            self.drive(11,self.machine.mac.line)
        self.clock.at(self.clock.now+self.machine.mmio, "mask.visible", visible,
                      priority=30,resource="mac")


class Timed(Machine):
    clock_type = PhaseClock

    def __init__(self,*args,mask_pct=50,mmio=0,tail=0,probe=0,**kwargs):
        super().__init__(*args,**kwargs)
        if not all(type(v) is int and v>=0 for v in (mask_pct,mmio,tail,probe)) or mask_pct>100:
            raise ValueError("invalid timing assumptions")
        self.mask_pct,self.mmio,self.tail,self.probe=mask_pct,mmio,tail,probe
        self.orion=TimedOrion(self)
        base=self.clock.snapshot
        self.clock.snapshot=lambda:dict(**base(), posted=self.orion.posted,
                                        requested=self.orion.request)
        self.admin_live = False

    def external(self,kind,value):
        if kind=="smart":
            # A prearranged quiet gap between batches on this port is required.
            if value not in (0,1):
                raise ValueError("two-port workload")
            port=value
            self.stats["admin_offered"]+=1
            if self.admin_live or self.sata.ports[port].active:
                self.clock.stopped="precondition_failed"
                return
            self.sata.now=self.clock.now//1000
            c=self.sata
            r,w=c.reads,c.writes
            c.admin(port,"smart")
            self.admin_live=True
            def finish():
                c.now=self.clock.now//1000
                c.finish_admin(port)
                self.admin_live=False
                self.stats["admin_done"]+=1
            cpu=(c.reads-r)*self.cost["read_mmio"]+(c.writes-w)*self.cost["write_mmio"]
            self.clock.submit("smart","task",lambda:Slice(cpu,0,finish))
            return
        if kind=="sata" and value in (0,1) and self.sata.ports[value].mode=="smart":
            self.clock.stopped="precondition_failed"
            return
        super().external(kind,value)

    def phase_cost(self, phase, units, nominal):
        return nominal

    def poll(self):
        mac,clock,cost=self.mac,self.clock,self.cost
        self.retry_version+=1
        version=self.retry_version
        steps=poll_steps(mac,**(self.first_fault or {}))
        self.first_fault=None
        slot=dict(time_ns=clock.now,state=mac.state(),delta=None,cpu_ns=None,end_ns=None,
                  main_ns=[],ext_ns=[],request_ns=None,result=None,write_ns=None,irq_ns=None)
        self.stats["polls"]+=1
        self.decisions.append(slot)
        irq0=clock.totals["irq"]
        cpu0=clock.totals["napi"]
        before=cost["rearm"]*self.mask_pct//100

        def finish(delta):
            elapsed=clock.now-slot["time_ns"]
            cpu=clock.totals["napi"]-cpu0
            irq=clock.totals["irq"]-irq0
            if elapsed!=cpu+irq:
                raise RuntimeError("unaccounted time within NAPI")
            slot.update(cpu_ns=cpu,end_ns=clock.now,delta=delta,irq_ns=irq)
            for k,field in (("tx","tx_descriptors"),("rx","rx_processed"),
                            ("attempts","refill_attempts"),("refill","refill_success"),
                            ("complete","complete_requests"),("completed","completions"),
                            ("rearm","rearms"),("map_errors","map_errors"),("alloc_errors","alloc_errors")):
                self.stats[field]+=delta[k]
            for key in ("tx","rx"):
                self.delays[key].extend(clock.now-self.arrivals[key].popleft()
                                        for _ in range(delta[key]))
            self.polling=False
            self.enable_poll()

        def advance():
            try:
                phase,units=next(steps)
            except StopIteration as stop:
                delta=stop.value
                if delta["stalled"]:
                    clock.stopped="no_progress"
                    return Slice(0,0,lambda:None)
                return Slice(0,0,lambda:finish(delta))
            ns=cost[phase]*units if units else 0
            if phase=="poll_base":
                ns+=self.probe
            elif phase=="read_main":
                slot["main_ns"].append(clock.now)
            elif phase=="read_ext":
                slot["ext_ns"].append(clock.now)
            elif phase=="complete_request":
                slot["request_ns"]=clock.now
                if mac.timer:
                    clock.at(clock.now+100_000_000,"retry",self.retry,resource="mac",
                             valid=lambda:self.retry_version==version)
            elif phase in ("complete_accept","complete_missed"):
                slot["result"]=phase=="complete_accept"
            elif phase=="rearm":
                ns=before
            elif phase=="write_mask":
                slot["write_ns"]=clock.now
                self.orion.publish()
                ns=cost["rearm"]-before+self.probe
            elif phase=="exit" and slot["write_ns"] is None:
                ns=self.probe
            ns=self.phase_cost(phase,units,ns)
            clock.detail.update(phase=phase,units=units,poll=self.stats["polls"])
            self.orion.drive(11,mac.line)
            return Slice(ns,0,lambda:clock.submit("napi.step","napi",advance))
        return advance()

    def run(self,events,horizon):
        super().run(events,horizon)
        if self.status=="success" and (self.orion.posted or self.admin_live):
            self.status="timeout"
        return self
