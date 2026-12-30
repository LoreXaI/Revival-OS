"""Private ARM926 transcripts -> public counts. Never export console text."""
from pathlib import Path
import hashlib
import json
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def delta(values, before):
    require(len(values) == len(before), "fields")
    result = [x-y for x, y in zip(values, before)]
    require(min(result) >= 0, "counter reversal")
    return result


def group(lines, label):
    return [s[len(label)+1:] for s in lines if s.startswith(label+' ')]


def reduce_run(directory, name, order):
    run = directory / name / 'run'
    raw = (run/'console').read_bytes()
    lines = [s.strip() for s in raw.decode(errors='replace').splitlines() if s.strip()]
    require(not any(x in s for s in lines for x in ('Oops:', 'Kernel panic', 'WARNING: CPU:', 'BUG:')), name)
    for check in ('OWNER-DEATH-OK', 'FINISH rc=0', 'RAM-CLOSED',
                  'VERIFIED LDMIA-U services raid1 2 1.0'):
        require(lines.count(check) == 1, check)
    require(group(lines,'ARMED') == ['23','0'] + order and lines.count('DISARMED') == 1+len(order)-(name=='drain'), 'owner')
    states = [list(map(int, x.split())) for x in group(lines, 'STATS')]
    require(states[0] == [0]*5, 'initial')
    result = dict(console_sha256=hashlib.sha256(raw).hexdigest(),
                  start_sha256=hashlib.sha256((run/'start.json').read_bytes()).hexdigest())
    if name == 'drain':
        require(len(states)==3 and states[1]==states[2] and
                0 < states[1][1] < 4096 and states[1][2:]==[0]*3, 'disarm during transfer')
        require('DRAIN-OK' in lines and lines.count('PROBE verify 16777253 OK') == 4, 'drain')
        return dict(result, counters=states)
    if name in ('live', 'errors'):
        checks = (['TWO-FILES OK','OTHER OK','LIVE OK'] if name == 'live' else
                  ['CLOSE 0','ENOSPC OK','PREFIX OK','RESET OK','CONTROL oddverify OK','CONTROL duoverify OK'])
        require(all(s in lines for s in checks), 'controls')
        require(states[1][1] == (1024 if name == 'live' else 32), 'adopted')
        require(states[-1][3] > 0 if name == 'errors' else states[-1][3:] == [0,0], 'errors')
        return dict(result, checks=checks, counters=states)
    size = 16777253
    parts = ['first','rewrite']*len(order)
    require(group(lines,'PART') == parts and group(lines,'DONE') == order, 'order')
    require(lines.count(f'PROBE send {size} OK') == len(parts) and
            lines.count(f'PROBE verify {size} OK') == 5*len(order), 'integrity')
    require(len(states) == len(parts)+1, 'stats')
    ns = list(map(int,group(lines,'WRITE_NS')))
    cpu = [list(map(int,s.split())) for s in group(lines,'TICKS cpu')]
    require(len(ns)==len(parts) and min(ns)>0 and len(cpu)==2*len(parts), 'window')
    copies = [list(map(int,s.split())) for s in group(lines,'COPIES')]
    if name.startswith('count'):
        require(len(copies)==len(states) and group(lines,'RXHEAD') ==
                ['112' if name.endswith('short') else '128'], 'observer')
        result['prefix_B'] = int(group(lines,'RXHEAD')[0])
    rows = result['rows'] = []
    for i, part in enumerate(parts):
        mode = int(order[i//2])
        ticks = delta(cpu[i*2+1],cpu[i*2])
        stats = delta(states[i+1],states[i])
        adopted = (4032 if name=='mixed' else 4096) if part=='first' else 0
        require(stats == ([4096,adopted,4096-adopted,0,0] if mode==23 else [0]*5),'offer')
        row = dict(part=part,mode=mode,write_ns=ns[i],ticks=ticks,
                   busy_ticks=sum(ticks[j] for j in (0,1,2,5,6,7)),stats=stats)
        if copies:
            d = delta(copies[i+1],copies[i])
            require(len(d)==21 and d[11:14]==[65,(8193 if mode==0 else 4097)-stats[1],
                                               size-4096*stats[1]], 'second copy')
            row.update(rpc_slots=d[0],tcp=d[1:11],second=d[11:])
        rows.append(row)
    return result


def main(root):
    pair = '0 20 23 23 20 0'
    orders = dict(g1=pair,short='20 23',mixed='23',errors='23',live='23',drain='23 0',count=pair)
    orders['count-short']='20 23'
    return {k:reduce_run(root,k,v.split()) for k,v in orders.items()}


if __name__ == '__main__':
    print(json.dumps(main(Path(sys.argv[1])), indent=2))
