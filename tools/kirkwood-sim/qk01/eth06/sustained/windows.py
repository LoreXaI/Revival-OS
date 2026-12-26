# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline F2.5 linear capture feasibility at specific application offsets."""
import json
from hashlib import sha256
from pathlib import Path
import sys
from . import EDGES, MIB, require
from .depth import F25, SIZE

# Keep the existing 25% engineering reserve for both banks independently.
POLL = (4096, 16384, 32768, 65536)
EVENT = POLL + (131072, 262144, 524288)
STEP = 8*MIB
CONTROL = 3*1024*MIB
TARGETS = sorted((*EDGES, CONTROL))


def envelope(count, length):
    require(type(count) is int and count > 0 and type(length) is int and length > 0,
            'positive historical count and extent')
    nominal = (count*length+SIZE-1)//SIZE
    return (5*nominal+3)//4


def banks(polls, events, ports):
    require(all(type(v) is int for v in (polls, events, ports)) and ports in (1, 2) and min(polls,events)>0, 'bank request')
    p = next((v for v in POLL if v >= polls), None)
    e = next((v for v in EVENT if v >= events and ports*v <= 524288), None)
    if not p or not e:
        return None
    return dict(polls_per_port=p, events_per_port=e, bytes=ports*(184*p+32*e))


def segment(size, offset, side):
    # Predeclare intervals for independent runs, never join non-contiguous data.
    require(0 < offset < size and side > 0, 'offset must have a following byte')
    lo = max(0, (offset//STEP-side)*STEP)
    hi = min(size, ((offset+STEP-1)//STEP+side)*STEP)
    return dict(offset_B=offset, start_B=lo, end_exclusive_B=hi,
                before_B=offset-lo, after_B=hi-offset, clipped=hi==size)


def estimate(raw):
    require(sha256(raw).hexdigest()==F25, 'history pin')
    source = json.loads(raw)
    records = source['per_id']
    require(len(records)==28, 'reference count')
    result = {}
    for side in (1, 2, 4):
        for extra in (0, 2, 4):
            # Two READs of additional lead and/or tail are sensitivity only.
            windows = [segment(EDGES[-1]+MIB, edge, side) for edge in TARGETS]
            length = max(w['end_exclusive_B']-w['start_B'] for w in windows)+extra*STEP
            modes = {}
            for mode in sorted(source['models']):
                limits = {key:max(envelope(r['modes'][mode][key],length)
                                  for r in records.values()) for key in ('polls','events')}
                modes[mode] = dict(upper=limits, single=banks(**limits,ports=1),
                                   dual=banks(**limits,ports=2))
            result[f'{side}+{extra}'] = dict(windows=windows, max_extent_B=length,
                                             extra_B=extra*STEP, profiles=modes)
    return dict(schema='eth06-f25-windows-v1', authorization=False,
                calibration=False, trace_mode=2, stride=1, history_sha256=F25,
                modeled_profiles=len(records), cases=result)


if __name__ == '__main__':
    print(json.dumps(estimate(Path(sys.argv[1]).read_bytes()),sort_keys=True,indent=2))
