# SPDX-License-Identifier: GPL-3.0-or-later
"""Project v2 arrivals onto individual calls of read_balance extracted from Linux."""
from hashlib import sha256
from pathlib import Path
import tempfile
import json
import sys
from .first import require
from .front import service, grants, START, M, END
from .native_matrix import LEADS, STEP
from .mdcheck.replay import compile_one, probe


def compare(lib, group, lead, params, expected):
    disk = origin = prefix = 0
    trace = bytearray()

    def pick(pos, marker, now, first, second, other):
        nonlocal disk, origin, prefix
        size = STEP if pos >= START else 128
        pending = int(first)+2*int(second)
        seq = 1<<disk if pos else 0
        args = ('ordinary', seq, pending, 1, group, 2*(pos-origin), 2*size)
        member, length, bit, flag, retry = probe(lib,*args)
        require((length,bit,flag,retry)==(size*2,int(not pos or disk==1),0,0),args)
        if pos<START:
            require(member==0,'short request moved')
            prefix += 1
        else:
            trace.append(member)
        if member!=disk:
            origin = pos
            disk = member
        return member

    r = service('one',lead=lead,pick=pick,pick_primer=True,**params)
    require(sha256(trace).hexdigest()==expected['sha256'] and len(trace)==expected['compared'],'sequence')
    require(all(expected[k]==v for k,v in r.items()),'service')
    return prefix,len(trace)


def withdraw(lib, lead, peer, gate):
    # Same calendar as v2, but retain real sequential ownership after the cut.
    # 'gate' removes the HDD hint only. No assignment to a designated disk.
    disk = origin = 0
    retained = None
    cut = 96*M

    def pick(pos, marker, now, first, second, other):
        nonlocal disk, origin, retained
        if marker >= cut and retained is None:
            retained = disk
        size = STEP if pos >= START else 128
        threshold = 0 if gate and marker >= cut else max(lead,STEP)
        args = ('ordinary', 1<<disk if pos else 0, int(first)+2*int(second), 1,
                threshold, 2*(pos-origin), 2*size)
        member = probe(lib,*args)[0]
        if gate and retained is not None:
            require(member==retained,'native continuity')
        if member!=disk:
            disk,origin = member,pos
        return member

    schedule = grants(lead,4096,0,False,END,cut)
    r = service('one',lead=lead,schedule=schedule,pick=pick,pick_primer=True,peer=peer)
    return dict(at_cut=retained, **r)


def run(md, data):
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        lib = compile_one(md,Path(tmp),'relative512')
        for scenario, params in data['cases'].items():
            for lead in LEADS:
                key = f'{scenario}-{lead}'
                results[key] = compare(lib,max(lead,STEP),lead,params,data['results'][key]['idle'])
        pressure = {f'{lead}-{peer}-{gate}':withdraw(lib,lead,peer,gate)
                    for lead in LEADS for peer in (100,40) for gate in (0,1)}
    return dict(withdraw=pressure, short_and_wide_by_case=results, totals=list(map(sum,zip(*results.values()))))


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_bytes())),
                     indent=2,sort_keys=True))
