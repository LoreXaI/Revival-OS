# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce ARM926 pipeline traces. All times are monotonic guest observations."""
import json
from pathlib import Path
import re
import sys
from collections import namedtuple
from read04.mdcheck.replay import digest, require

Event = namedtuple('Event','t kind page a b')


def dose(body, name, size, offset):
    require('DATA-OK 20971520' in body, 'payload')
    edges = [tuple(map(int,row)) for row in re.findall(r'^EDGE (\d+) (\d+) (\d+) (\d+)$',body,re.M)]
    require([p for t,u,p,q in edges] == list(range(3840+offset,4864+offset,size//4)), 'edges')
    pend = 524288 if name=='queue' else 0
    require(all(t<=u and q==pend for t,u,p,q in edges), 'receiver queue')
    events = [Event(int(t),k,int(p),int(a),int(b)) for t,k,p,a,b in
              re.findall(r'^PLX (\d+) (\w+) (\d+) (\d+) (\d+)$',body,re.M)]
    events.sort(key=lambda e:e.t)

    def all_of(kind, page=None):
        return [e for e in events if e.kind==kind and (page is None or e.page==page)]

    def first(kind,page):
        rows = all_of(kind,page)
        return rows[0] if rows else None

    markers = all_of('marker')
    grows = all_of('grow')
    require(markers and all(e.a==0 for e in all_of('end')), 'marker or read error')
    actor = name!='local'
    if actor:
        require(all_of('actor') and all(e.a==65536 for e in all_of('actor')), 'actor geometry')
    waits = all_of('wait')
    # A callback may initiate a new window before waiting for its own data.
    prior = 0
    for m in markers:
        end = first('end',m.page)
        for w in all_of('wait',m.page):
            if not m.a and end and m.t<w.t<end.t and any(m.t<b.t<w.t for b in all_of('bio')):
                prior += 1
                break
    mature = previous = late = tail = covered = 0
    for g in grows:
        require(g.a==g.page+32 and g.b==g.page+128 and first('marker',g.page), 'grant')
        if not first('grow',g.page-128):
            continue
        prev = first('bio',g.page-96)
        if not prev or prev.a!=128:
            continue
        mature += 1
        late += int(not first('marker',g.page).a)
        if actor:
            done = [first('actor',p) for p in range(g.page-96,g.page,16)]
            previous += int(all(e and e.t<first('marker',g.page).t for e in done))
        else:
            previous += int(any(p+size//4==g.page and u<first('marker',g.page).t for t,u,p,q in edges))
        bio, end = first('bio',g.a),first('end',g.a)
        if bio and end:
            covered += 1
            tail += int(any(bio.t<e.t<end.t and g.page<=e.page<g.a
                            for e in all_of('actor' if actor else 'copy')))
    idx = grows[0].page if grows else None
    chunk = first('actor',idx) if actor and grows else None
    return dict(path=name,kib=size,markers=len(markers),req_pages=sorted(set(e.b for e in markers)),
                not_ready=sum(not m.a for m in markers),submit_before_wait=prior,wait=len(waits),
                first_grow=idx,actor_left_kib=chunk.b//1024 if chunk else None,
                grants=len(grows),mature=mature,not_ready_mature=late,previous384=previous,
                tail_seen=tail,tail_pairs=covered)


def report(base, mode="ref"):
    pins = json.loads((base/'build.json').read_text())
    out = {'build':pins,'runs':[]}
    require(mode in ("ref","phase"), 'mode')
    ra = base/'base/source/mm/readahead.c'
    require(digest(ra)==pins['readahead.c'], 'source')
    if mode=='phase':
        from pipeline01.phase import OLD, NEW
        ref = base.parent/'base/source/mm/readahead.c'
        require(ref.read_text().replace(OLD,NEW)==ra.read_text() and NEW in ra.read_text(), 'phase delta')
    for i in ([0,2] if mode=='phase' else range(4)):
        folder = base/f'run{i+1}'
        trial = folder/'trial'
        start = json.loads((trial/'start.json').read_text())
        for fn, pin in json.loads((trial/'end.json').read_text()).items():
            require(digest(trial/fn)==pin, fn)
        require(start['boot']['kernel']==pins['native'] and start['kit']['raid1.ko']==
                '6ec4adcdeb62b21182223669dc932e86866b778ee35932636e97f1283a3676b6', 'identity')
        opts = (folder/'guest.py').read_text()
        slow = 'throttling.bps-read=16777216' in opts
        shift = 'lseek(fd,M/8,SEEK_SET)' in (folder/'probe.c').read_text()
        require((slow,shift)==(bool(i%2),bool(i//2)), 'design')
        raw = (trial/'console').read_bytes().decode().replace('\r','')
        require(not re.search(r'BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED',raw), 'warning')
        for token in ['RA-RESTORED','PASS-READ03','VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0','System halted instead']:
            require(token in raw,token)
        rows = []
        for n in ('local','drain','queue','nfs'):
            for k in (128,256):
                body = raw.split(f'BEGIN {n} {k}\n')[1].split(f'END {n} {k}\n')[0]
                rows.append(dose(body,n,k,32*shift))
        rpc = [int(x) for x in re.findall(r'^\s*READ:\s+(\d+)\s',raw,re.M)]
        require(len(rpc)==2,'RPC read count')
        out['runs'].append(dict(id=i+1,offset_kib=128*shift,limit_mib_s=16 if slow else None,
                                rpc_read=[rpc[0],rpc[1]-rpc[0]],rows=rows,
                                files={str(f.relative_to(folder)):digest(f) for f in
                                       (folder/'guest.py',folder/'probe.c',folder/'services.sh',
                                        trial/'console',trial/'start.json',trial/'end.json')}))
    return out


if __name__ == '__main__':
    print(json.dumps(report(Path(sys.argv[1]),*sys.argv[2:]),indent=2,sort_keys=True))
