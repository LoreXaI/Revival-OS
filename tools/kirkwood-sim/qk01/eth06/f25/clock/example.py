# SPDX-License-Identifier: GPL-3.0-or-later
"""Fully synthetic fixture, no real TCP, no network access."""
import json
from struct import pack
if __package__:
    from . import decode, qk_consumer
else:
    import decode, qk_consumer


def row(t, kind, poll=0, irq=0, seq=0, ack=0, length=0, flags=0, segments=0):
    return pack('<Q6I', t, poll, irq, seq, ack, length, kind<<24 | flags<<16 | segments)


def meta(n=7, **kw):
    d=dict(port=0, capacity=4096, seen=n, saved=n, lost=0, errors=0,
           unanchored=0, trigger=False, circular=False, tail_remaining=0)
    d.update(kw)
    return d


SYNC=[[0,110,110,20],[1000,1110,1110,1020]]
# Arbitrary synthetic offsets, deliberately asymmetric path slack.
LOCAL=[row(200,5,length=1448,flags=16,segments=1),row(270,1,0,1),row(280,2,1,1,length=64),
       row(300,4,1,1,ack=1448,flags=16,segments=1),row(310,3,1,1,length=1),
       row(330,6,1,1,length=1448,segments=1,flags=3),
       row(340,7,1,1,length=1448,segments=1,flags=3,ack=0xfffffff5)]
POLICY=dict(drift_ppm=0,sync_error_ns=0,tx_path_ns=[0,None],
            ack_path_ns=[0,None],wire_complete=True)


def fixture(receiver=False):
    # Only the fields consumed from eth06.sequence.analyse.
    tx=dict(ns=120,seq=71,end=1519,ack=91,payload_B=1448,flags=16,sack=[])
    rx=dict(ns=180,seq=91,end=91,ack=1519,payload_B=0,flags=16,sack=[])
    if receiver:
        tx['ns'],rx['ns']=80,220
    return dict(schema="eth06-sequence-v1", connections=[dict(directions=[
        dict(side=i, origin="syn", events=[event]) for i,event in enumerate((tx,rx))])])


def demo(receiver=False):
    records=list(LOCAL)
    if receiver:
        records=[row(170,1,0,1),row(180,2,1,1,length=64),
                 row(200,4,1,1,length=1448,flags=16,segments=1),
                 row(210,3,1,1,length=1),row(300,5,1,1,ack=1448,flags=16,segments=1)]
    decoded=decode.decode(b''.join(records), meta(len(records),trigger=not receiver,tail_remaining=0 if receiver else 64))
    x=decode.export(decoded,receiver=receiver,error_ns=0)
    args=dict(local_side=int(receiver),origins=[91,71] if receiver else [71,91],
              end_to_end=True, error_ns=0, local_complete=x['local_complete'],
              receiver=receiver, **POLICY)
    q=qk_consumer.consume(fixture(receiver),x['local'],SYNC,**args)
    missing=qk_consumer.consume(fixture(receiver),x['local'],None,**args)
    return dict(synthetic=True, fit_allowed=False, decoded=decoded, qk=q, without_clock=missing)


if __name__=="__main__":
    print(json.dumps(dict(sender=demo(),receiver=demo(True)),indent=2,sort_keys=True))
