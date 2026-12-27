# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the frozen public excerpt offline. No guest or privileged setup."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

PIN = 'e1abaf159a329313994445859db0275727173c0bd7d38d0b967bd6918644be0c'
LABELS = 'DelayedACKLost TCPDSACKOldSent TCPDSACKOfoSent DelayedACKs DelayedACKLocked'.split()


def require(value):
    if not value:
        raise ValueError('inconsistent guest evidence')


def check(raw):
    require(sha256(raw).hexdigest() == PIN)
    run = json.loads(raw)
    for name in ('f6_guest.py','f6_guest.c','qk_tcp/endpoint.c','qk_tcp/run.py','sequence.py'):
        source = Path(__file__).parent / name
        require(sha256(source.read_bytes()).hexdigest() == run['pins'][name])
    result = dict(control=[], already_acked=[], first_ack_dsack=[], excluded=[])
    plan = product((65160,63712,5792), (False,True), ('native','after_ack','early'))
    for i, (row, key) in enumerate(zip(run['rows'], plan, strict=True), 1):
        require((row['prefix_B'],row['quickack_zero'],row['mode']) == key)
        require(row['mss']==1448 and row['verified_B']==9*65536 and not row['pre_arm_retrans'])
        require(row['syn']==[dict(ts=True,sack_permitted=True)]*2)
        original = row['original']
        require(original['timestamp'] and original['flags']==24 and original['size_B']==376)
        inject = row['injected_ns']
        require(row['duplicate_identical']==(inject is not None)==(key[2]!='native'))
        acks = row['covering_acks']
        require(acks and all(a['ns']>=0 for a in acks))
        counters = [row['counters'][name] for name in LABELS]
        if not row['eligible']:
            require(row['sender_retrans']==1 and not row['exact_geometry'])
            result['excluded'].append(i)
            continue
        require(not row['sender_retrans'] and row['exact_geometry'])
        require((row['suffix_segments']-1)*1448+376==65536-key[0])
        require(counters[2]==counters[4]==0 and counters[3] in (0,1))
        if inject is None:
            require(len(acks)==1 and not acks[0]['exact_tail_dsack'] and counters[:2]==[0,0])
            result['control'].append(i)
            continue
        require(counters[:2]==[1,1] and acks[-1]['exact_tail_dsack'] and acks[-1]['ns']>inject)
        if acks[0]['exact_tail_dsack']:
            require(len(acks)==1 and counters[3]==0)
            result['first_ack_dsack'].append(i)
        else:
            require(len(acks)==2 and acks[0]['ns']<inject)
            result['already_acked'].append(i)
    for i in (15,18):
        r = run['rows'][i-1]
        require(i in result['first_ack_dsack'] and r['original']['last_ack_B']==5792
                and not r['intermediate_ack_B'])
    return result


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1]).read_bytes()),sort_keys=True))
