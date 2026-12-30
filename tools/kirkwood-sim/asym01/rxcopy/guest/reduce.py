#!/usr/bin/env python3
"""Offline guest reduction. Export only a list of admitted measurements and controls."""
import hashlib
import json
import re
import sys
from pathlib import Path
from stage import ORDERS, render

DOSE = 8*1024**2 + 37
RUNS = dict(pair='pair2', count='count2', reset='ctl4', native='native1',
            same='same1', separated='ctl3', off='ctl2', original='ctl1')
PIN = {'pair': 'ed224e9820da806117b71927d992eb0c38e40cfdda4669ed94886e3b78d72295',
       'count': 'b8f48c0652d29310cde3b3fc895b5aac9905b5eb5ef0bb17db7bc8db92163864',
       'native': 'c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e'}
SHA = lambda b: hashlib.sha256(b).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def extract(root):
    records = {}
    for key, name in RUNS.items():
        d = root/name
        info = json.loads((d/'start.json').read_bytes())
        log = (d/'console').read_bytes()
        s = log.decode().replace('\r','')
        require(not re.search(r'WARNING:|Kernel panic|BUG:|Oops:',s), name)
        lines = [l.strip() for l in s.splitlines() if re.fullmatch(
            r'(?:ARM|PART|TICKS cpu|WRITE_NS|PROBE|STATS|COPIES|WRITE:|COMMIT:|VERIFIED-RAM|CONTROL|ENOSPC|PREFIX|RESET|MISMATCH|FINISH|RETURN) [a-zA-Z0-9:= ]+|VETO-BUSY|RAM-CLOSED|VERIFIED LDMIA-U services raid1 2 1.0',l.strip())]
        closed = (d/'end.json').exists()
        if closed:
            m = json.loads((d/'end.json').read_bytes())
            require(m == {'console':SHA(log),'start.json':SHA((d/'start.json').read_bytes())}, name)
        records[key] = dict(console=SHA(log), start=SHA((d/'start.json').read_bytes()),
                            boot=info['boot'], probe=info['kit']['probe'],
                            script=info['kit']['services.sh'], closed=closed, lines=lines)
    return records


def diff(a,b):
    require(len(a)==len(b) and all(y>=x for x,y in zip(a,b)), 'counter')
    return [y-x for x,y in zip(a,b)]


def values(s):
    return [int(i) for i in s.split()[1:]]


def review(data):
    require(set(data)==set(RUNS), 'run list')
    report = {}
    for key,r in data.items():
        lines = r['lines']
        complete = key in ('pair','count','native','reset')
        require(r['closed']==complete, key)
        if key in ('pair','count','native','same','reset'):
            require(SHA(render(key).encode())==r['script'], 'fixture '+key)
            kind = 'native' if key in ('native','same') else 'pair' if key=='pair' else 'count'
            require(r['boot']['kernel']==PIN[kind], 'image')
        if not complete:
            if key=='separated':
                require('FINISH rc=0' in lines and not r['closed'], 'shutdown timeout')
            else:
                require('FINISH rc=1' in lines, 'expected exclusion')
                if key!='original':
                    require('MISMATCH 0 0 57' in lines, 'local reset')
            continue
        require(lines[-3:]==['RAM-CLOSED','VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0'], key)
        require(lines.count('RETURN 32768')==2 and 'VETO-BUSY' in lines, key)
        if key in ('native','reset'):
            for msg in ('ENOSPC OK','PREFIX OK','RESET OK','PROBE read 33554569 OK',
                        'CONTROL oddverify OK','CONTROL duoverify OK'):
                require(lines.count(msg)==3, key+' '+msg)
            if key=='reset':
                require([values(l) for l in lines if l.startswith('STATS ')]==
                        [[0]*5,[640,544,32,2,0],[1280,1088,64,4,0]],'partial')
            continue
        profiles = ORDERS[key].split()
        starts = [i for i,l in enumerate(lines) if l.startswith('ARM ')] + [len(lines)]
        require(len(starts)==1+len(profiles), 'arms')
        last = [0]*5
        report[key]=[]
        for n, profile in enumerate(profiles):
            kb,align,page = map(int,profile.split(':'))
            block = lines[starts[n]:starts[n+1]]
            require(block[0]==f'ARM {align} {page} {kb}' and f'VERIFIED-RAM {align}:{page}' in block, 'order')
            require(block.count(f'PROBE send {DOSE} OK')==2 and block.count(f'PROBE verify {DOSE} OK')==5,'bytes')
            w,c = [values(l) for l in block if l.startswith(('WRITE:','COMMIT:'))]
            calls = 2*(8192//kb+1)
            require(w[:4]==[calls,calls,0,2*(DOSE+3)+calls*116] and c[:3]==[2,2,0], 'rpc')
            for phase in ('first','rewrite'):
                a = block.index('PART '+phase)
                b = block.index('PART rewrite') if phase=='first' else len(block)
                rows = block[a:b]
                totals, = [values(l) for l in rows if l.startswith('STATS ')]
                delta = diff(last,totals)
                last = totals
                move = bool(page and phase=='first')
                require(delta==[2048*bool(page),2048*move,2048*(page and not move),0,0], 'handoff')
                clocks = [list(map(int,l.split()[2:])) for l in rows if l.startswith('TICKS cpu ')]
                ticks = diff(*clocks)
                busy = sum(ticks[j] for j in (0,1,2,5,6,7))
                wall, = [values(l)[0] for l in rows if l.startswith('WRITE_NS ')]
                out = dict(profile=profile, part=phase, moved=delta[1], cached=delta[2])
                if key=='pair':
                    out.update(wall_ns=wall,busy_ticks=busy)
                else:
                    counts = diff(*[values(l) for l in rows if l.startswith('COPIES ')])
                    require(len(counts)==21 and counts[3]>=DOSE and counts[11]==calls//2, 'observer')
                    expected = [1,37,0] if move else ([2049,DOSE,2048] if align else [4097,DOSE,0])
                    require(counts[12:15]==expected, 'file copies')
                    out.update(holes=counts[0],tcp=counts[1:11],file=counts[11:])
                report[key].append(out)
    return report


if __name__=='__main__':
    source = Path(sys.argv[1])
    rows = extract(source) if source.is_dir() else json.loads(source.read_text())
    summary = review(rows)
    print(json.dumps(rows if '--extract' in sys.argv else summary, sort_keys=True, indent=1))
