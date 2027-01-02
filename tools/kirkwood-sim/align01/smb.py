# SPDX-License-Identifier: GPL-3.0-or-later
"""SMB3 cli_pull sensitivity. No mounts, sockets or NAS operations."""
from collections import deque
from hashlib import sha256
from itertools import product
import json
from math import ceil
from pathlib import Path
from statistics import median

from sim07b.geometry import delivery

ROOT = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence'
PINS = {
    'eth06/live-92-v1/physical': 'f7f065c93b8b6a8dbe2ff56ee8db6322b18c49e921edda8b70bd37c1200dde99',
    'eth06/physical-94-v1/extras': '71f042f83f628ee3b1a75a8b701ac7bbaa67f5d5e5d8e33cb3703bf7437707b0',
    'eth06/physical-94-v1/igb': '1d6078c34372a316a8518cdf15fe6ec0ed127a357fdd3626c2422f06855e22d4',
    'eth06/f6-86-v1/smb': '4a8f17211c91fdadbf1a0acf01707d7eb59d741ba957cfc2409e44cc50a5f3cb',
    'pipeline-01/v1/services': 'bf36ce0ed3b2443ddea6a303007917256607bf2b11a9d89f72eb8902794449e9',
}
M = 1024  # KiB
CPU = {'sign': 20020/264, 'encrypt': 8580/264}  # historical worker ms per MiB


def load(key):
    raw = (ROOT/(key+'.json')).read_bytes()
    if sha256(raw).hexdigest() != PINS[key]:
        raise ValueError(key)
    return json.loads(raw)


def slots(cap, window):
    """Page-aligned effective MaxRead and iosize in KiB. Zero means default."""
    if cap < 4 or cap % 4 or window < 0:
        raise ValueError('geometry')
    return min(256, ((window or 16*M) + cap-1)//cap)


def pull(cap, window=0, *, size=264*M, credits=8192, large_mtu=True,
         cpu=CPU['encrypt'], fixed=.15, wire=110, delay=.2, copy=.3, serial=False, budget=None):
    """FIFO production, wire and callbacks. KiB, ms, MiB/s. No request reordering."""
    if min(size,credits,wire)<=0 or min(cpu,fixed,delay,copy)<0:
        raise ValueError('scenario')
    width = slots(cap,window)
    if budget is not None and (serial or budget<0 or width>2):
        raise ValueError('only one other pending READ in delayed-drain control')
    chunks = [min(cap,size-i) for i in range(0,size,cap)]
    sent = [0]*len(chunks)
    received = [0]*len(chunks)
    callbacks = deque()
    now = engine = link = 0.
    pos = peak = nreads = nbytes = live = high = 0
    floor = available = credits
    marks = [0.]
    bins = [0.]
    while pos < len(chunks):
        # Only one pending subrequest per chunk. Credits return at callback.
        for j in range(pos,min(pos+width,len(chunks))):
            if not available:
                break
            if sent[j] != received[j] or sent[j] == chunks[j]:
                continue
            n = min(chunks[j]-sent[j],64*(available if large_mtu else 1))
            cost = (n+63)//64
            available -= cost
            floor = min(floor,available)
            sent[j] += n
            nreads += 1
            live += n
            high = max(high,live)
            waiting = now <= engine
            engine = max(engine,now,link if serial else 0)+fixed+cpu*n/M
            # At most two slots. If another job is ready before first output,
            # send a limited prefix, then wait for the next job to finish.
            if budget is not None and callbacks and waiting:
                end,i,length,debit = callbacks[-1]
                rest = 1000*max(0,length-budget)/(M*wire)
                if rest > 0:
                    link = max(end-delay,engine+rest)
                    callbacks[-1] = (link+delay,i,length,debit)
            link = max(link,engine)+1000*n/(M*wire)
            callbacks.append((link+delay,j,n,cost))
            peak = max(peak,len(callbacks))
        when,j,n,cost = callbacks.popleft()
        now = max(now,when)
        available += cost
        received[j] += n
        while pos<len(chunks) and received[pos]==chunks[pos]:
            now += copy*chunks[pos]/M
            live -= chunks[pos]
            nbytes += chunks[pos]
            marks.append(now)
            if nbytes//(8*M) >= len(bins):
                bins.append(now)
            pos += 1
    if live or nbytes!=size or available!=credits or callbacks:
        raise ValueError('unbalanced client')
    gaps = [b-a for a,b in zip(marks,marks[1:])]
    blocks = [b-a for a,b in zip(bins,bins[1:])]
    return dict(cap=cap,window=window,peak=peak,reads=nreads,floor=floor,
                held=high,cpu_ms_mib=round(cpu+fixed*nreads*M/size,3),rate=round(size*1000/(M*now),3),
                first=round(gaps[0],3),second=round(gaps[1],3) if len(gaps)>1 else None,worst=round(max(gaps),3),
                p99=round(sorted(gaps)[ceil(.99*len(gaps))-1],3),
                median8=round(median(blocks),3) if blocks else None)


def check_archives():
    checks = {}
    seen = set()
    for path, key in zip(list(PINS)[:3], ('admitted','rows','windows')):
        for r in load(path)[key]:
            pred = pull(r['cap_B']//1024,r['window_B']//1024,size=49*M)
            triple = [pred[k] for k in ('reads','peak','floor')]
            if triple != [r['reads'],r['peak_reads'],r['credit_floor']] or r['trace_sha256'] in seen:
                raise ValueError(r['id'])
            seen.add(r['trace_sha256'])
            checks[r['id']] = triple
    guest = {}
    for case in load('eth06/f6-86-v1/smb')['results']:
        obs = delivery(case)
        pred = pull(obs['cap_KiB'],obs['buffer']//1024,size=49*M)
        if (pred['peak'],pred['reads'])!=(obs['depth'],obs['requests']):
            raise ValueError(obs['id'])
        guest[obs['id']] = [pred[k] for k in ('cap','window','reads','peak','held')]
    if (len(checks),len(guest))!=(12,10):
        raise ValueError('missing traces')
    services = load('pipeline-01/v1/services')
    gaps = {}
    for mode,cpu in CPU.items():
        obs = services['smb-final/'+mode]
        reference = pull(8*M,cpu=cpu)
        gaps[mode] = [obs['first_in_16']['median_ms'],obs['ninth_in_16']['median_ms'],
                      reference['first'],reference['worst']]
    return dict(physical=checks,arm926=guest,rc2_medians_vs_model_first_max=gaps)


def frontier(rows):
    # Maximise rate, minimise longest delivery gap, payload held and READ count.
    def score(r):
        return (-r['rate'],r['p99'],r['worst'],r['held'],r['reads'],r['cpu_ms_mib'])
    return [i for i,a in enumerate(map(score,rows)) if not any(
            b!=a and all(x<=y for x,y in zip(b,a)) for b in map(score,rows))]


def study(cpu):
    rows = [pull(cap,w,cpu=cpu) for cap in (256,1024,2048,4096,8192)
            for w in dict.fromkeys((0,cap,2*cap)) if w<16*M]
    cases = {}
    for tag,kw in [('base',{}),('slow_reply',dict(delay=10)),('serial',dict(serial=True)),
                   ('slow_pc',dict(copy=20)),('heavy',dict(fixed=1.5))]:
        cases[tag] = [[v['rate'],v['worst']] for c,w in ((8192,0),(8192,64),(1024,2048),(1024,0))
                      for v in [pull(c,w,cpu=cpu,**kw)]]
    drain = [pull(8192,cpu=cpu,budget=b) for b in (0,256,4096,8192)]
    # Matched QD2 versus default and QD1 at the same cap. Include high RTT.
    rank = {}
    for cap,w in ((1024,0),(1024,1024),(8192,0)):
        deltas = []
        for f,d,c,tx in product((.15,1.5),(.2,10,50),(.3,20),(False,True)):
            k = dict(cpu=cpu,fixed=f,delay=d,copy=c,serial=tx)
            a,b = pull(cap,w,**k),pull(1024,2048,**k)
            deltas.append(100*(b['rate']/a['rate']-1))
        rank[f'{cap}/{w}'] = [round(x,3) for x in (min(deltas),median(deltas),max(deltas))]
    return dict(rows=rows,frontier=frontier(rows),cases=cases,drain=drain,qd2_delta_pct=rank)


def report():
    checks=check_archives()
    return dict(schema='align01-smb-v1',pins=PINS,validation=checks,
                units='KiB, MiB/s, ms, 64 KiB credits',fit=False,
                mode={k:study(v) for k,v in CPU.items()},
                pressure={str(c):pull(8192,credits=c) for c in (8192,128,64,16)},
                no_large_mtu=pull(8192,large_mtu=False))


if __name__ == '__main__':
    print(json.dumps(report(),sort_keys=True,indent=2))
