"""Parametric host-only C2. No edits to K5, no kernel driver."""
from functools import lru_cache
from itertools import product
from pathlib import Path
import sys
from types import FunctionType

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"kirkwood-sim"))
from core.timed import Timed
from devices import timed_mac

TX=(8,16,24,32,48,64,96,128)
RX=TX[:6]
GRID=tuple(product(TX,RX,TX))
BASE=(64,64,64)


def bind(fn,key,value):
    return FunctionType(fn.__code__,dict(fn.__globals__,**{key:value}),fn.__name__,fn.__defaults__,fn.__closure__)


@lru_cache(maxsize=8)
def steps_for(refill):
    return bind(timed_mac.poll_steps,"REFILL",refill)


def poll_steps(mac,budget=64,*,credits=BASE,fail_at=None,map_error_at=None):
    tx,rx,refill=credits
    if (mac.stage!="c2" or any(type(v) is not int for v in credits) or tx not in TX or
            rx not in RX or refill not in TX or type(budget) is not int or budget<0):
        raise ValueError("outside the C2 grid")
    effective=min(budget,rx)
    mac.tx_credit=tx
    result=yield from steps_for(refill)(mac,effective,fail_at=fail_at,map_error_at=map_error_at)
    if effective and result["returned"]==effective:
        # Keep ownership, signal a repoll against the caller's budget, not the inner cap.
        result["returned"]=budget
    return result


class Experiment(Timed):
    def __init__(self,credits=BASE,selector=None,**kw):
        super().__init__("c2",**kw)
        self.credits=credits
        self.selector=selector
        self.used=[]
        def local(mac,**fault):
            if self.selector:
                self.credits=self.selector(self.decisions,self.clock.now,self.credits)
            self.used.append(self.credits)
            return poll_steps(mac,64,credits=self.credits,**fault)
        self._poll=bind(Timed.poll,"poll_steps",local)

    def poll(self):
        return self._poll(self)
