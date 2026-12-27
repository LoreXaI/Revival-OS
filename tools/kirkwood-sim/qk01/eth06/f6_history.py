# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the two-length explanation of retransmissions, without fitting it."""
import csv
import json

from .f6_ack import ROOT, PINS as ACK
from .t0_85.reduce85 import read, require

PINS = {
    'turn83-v1/ack.json': '6b7e5201a967a2ef6b5a3a0d45eeb04f325723eec42844b268b81e0d5c64ad69',
    'flows83-v1/flows.csv': '8f578f6e5b872e469f9309780e55fe1c07ffdfd1105d8941f4b00c5f98b4f1c9',
    'turn84-v1/ladder-84.json': '45704c76773927c118bddf9e17c1f91b4031a8c198f2411ee5435bb61c3d639f',
    'turn84-v1/plateau-84a.json': '8c4850469e741d21153e5bb8f485e41840cfc709a7f7664f181730ec1e6bf065',
    't0-85-v1/observed.json': ACK['t0-85-v1/observed.json'],
}


def row(name, direction, n, size, dsack, rto):
    require(min(n, size, dsack, rto) >= 0 and bool(n) == bool(size), 'bad totals')
    mss = 1448
    tail = 65536 % mss
    k, rem = divmod(n*mss - size, mss - tail)
    return dict(name=name, direction=direction, retrans=n, retrans_B=size,
                dsack=dsack, rto=rto, tails_if_two_lengths=k if n and not rem and 0 <= k <= n else None,
                matches_tail_only=bool(n) and size == n*tail)


def counters(name, direction, t):
    return row(name, direction, t['total_retrans'], t['bytes_retrans'],
               t['dsack_dups'], t['total_rto'])


def run():
    old, flows, ladder, plateau, validation = [
        json.loads(read(ROOT/k,v)) if k.endswith('.json') else
        list(csv.DictReader(read(ROOT/k,v).decode('ascii').splitlines()))
        for k,v in PINS.items()]
    f1 = [counters(case, direction.lower(), t) for direction,g in old['f1'].items()
          for case,t in g['totals'].items()]
    previous = [row(r['flow_id'], r['nas_direction'], int(r['retrans']), int(r['retrans_B']),
                    int(r['dsack']), int(r['rto'])) for r in flows]
    stage = []
    for r in ladder['rows'] + plateau['rows']:
        tx = r['tx']
        require(tx['mss'] == [1448,1448], 'MSS changed')
        item = counters(r['id'], r['role'], tx['tcp'])
        stage.append(dict(**item, offer=r['offer_MiB_s'], size_B=r['size_B'],
                          original_segments=tx['tcp']['data_segs_out']-item['retrans'],
                          receiver_ooo=r['receiver_ooo'], sender_global=r['sender_global']))
    post = [counters(w['index'], w['case'][:2], w['metrics'])
            for w in validation['windows'] if w['status']=='complete']
    require((len(previous),len(stage),len(post))==(22,16,14), 'coverage')
    return dict(schema='eth06-f6-history-v1', inputs=PINS, post_hoc=True,
                fit_allowed=False, selection_allowed=False, f1_group_totals=f1,
                per_flow_83=previous, per_flow_84=stage, per_window_85=post,
                scope='Separate groups. MSS 1448, tail 376 B. Arithmetic compatibility only. '
                      'Null means no repeats or inconsistent with only these two lengths. '
                      'Offer zero denotes unpaced. Global TCP counters cover other sockets.')
