"""OPT-02: extract numeric records from private guest output or replay a public sample."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re

E = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/opt02/v1'
RUNS = ('up down duo write wide2 rev ctrl16 ctrl64 t1 t2 t3 t4 seq '
        's16 s64 ctrl32 ctrl128 veto64 raAC raDB raBD raCA').split()
M = 2**20


def need(cond, message):
    if not cond:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(directory):
    run = {}
    for name in RUNS:
        folder = directory/name
        text = (folder/'console').read_text().replace('\r', '')
        hashes = json.loads((folder/'end.json').read_bytes())
        need(hashes == {n: sha(folder/n) for n in ('console', 'start.json')}, name)
        need('FINISH rc=0' in text and 'VERIFIED LDMIA-U services raid1 2 1.0' in text, name)
        start = json.loads((folder/'start.json').read_bytes())
        need(start['tag'] == 'LDMIA-U' and start['mode'] == 'services', name)
        data = []
        for line in text.splitlines():
            if line.startswith('127.0.0.1:/tmp/data /tmp/nfs-read nfs '):
                line = 'mount ' + ' '.join(re.search(r'rsize=(\d+),wsize=(\d+)', line).groups())
            elif re.match(r'^\s+(FSINFO|COMMIT|WRITE|READ): ', line):
                line = line.lstrip()
            elif name.startswith('ra') and 'sym53c8xx' in line:
                irq, count, *_ = line.split()
                line = 'IRQ '+irq.rstrip(':')+' '+count
            elif line == 'GUARD-OK':
                pass
            elif not re.match(r'^(RA|RA-INITIAL|RA-RESTORED|LIMIT|EXPLICIT|START|LIVE|STOPPED|RESTORED|DOSE|HTTP|LIGHT|CPU|RPC|MD|B|C|MEM|IO|GAPS|class|nfs|sendfile|WRITE-OK|proc3) ', line):
                continue
            need(re.fullmatch(r'[0-9A-Za-z_ :\t-]+', line), 'unexpected field')
            data.append(line.split())
        run[name] = dict(pins=hashes, boot=start['boot'], kit=start['kit'], records=data)
    return dict(runs=run, excluded={k:sha(directory/k/'console') for k in ('wide', 'diag16')})


def diff(a, b):
    return [int(v)-int(u) for u, v in zip(a, b, strict=True)]


def reduce_run(name, data):
    records = data['records']
    result = []
    variant, counts, header = None, {}, None
    window = None
    block = None
    restored = False
    writes = []
    for i, (key, *row) in enumerate(records):
        if key == 'RA':
            window = int(row[0])
        elif key == 'class':
            header = row
        elif key in ('nfs', 'sendfile'):
            counts[key] = row
        elif key == 'LIVE':
            size, block = map(int, row)
            need(block == 1024*(size or 32), 'block')
        elif key == 'mount':
            if block is not None:
                need(list(map(int, row)) == [block, block], 'negotiated')
        elif key == 'STOPPED':
            need(list(map(int, row)) == [size, block], 'stop')
            block = None
        elif key == 'RESTORED':
            need(row == ['32768'] and block is None, 'restore')
            restored = True
        elif key == 'LIGHT':
            variant = row[0]
        elif key == 'WRITE-OK':
            start, end = [v for v in records[:i] if v[0] == 'proc3'][-2:]
            delta = diff(start[1:], end[1:])
            need(delta[8] == 8192//int(row[0]) and delta[22] == 1, 'write')
            writes.append(dict(limit_KiB=int(row[0]), writes=delta[8], commits=delta[22]))
        elif key in ('DOSE', 'HTTP'):
            http = key == 'HTTP'
            kind = 'sendfile' if http else 'nfs'
            mode = row[0]
            amount, first, last = map(int, row[1:])
            wall = last if http else first
            size_mib = amount/M
            values = {}
            for k, *v in records[i+1:]:
                if k == 'GAPS':
                    times = sorted(map(int, v))
                    break
                values.setdefault(k, []).append(v)
            else:
                raise ValueError('missing duration')
            need(sum(times) == wall and len(times) in (1, 8, 33, 128), 'gaps')

            def delta(label, skip=0):
                a, b = values[label]
                return diff(a[skip:], b[skip:])

            ticks = delta('CPU', 1)
            busy = sum(ticks[:8])-sum(ticks[3:5])
            md = delta('MD')
            res = dict(mode=mode, MiB=size_mib, wall_ns=wall,
                       MiB_s=round(size_mib*1e9/wall, 4), busy_ticks=busy, softirq_ticks=ticks[6],
                       cpu_ms_MiB=round(busy*10/size_mib, 4),
                       md_reads=md[0], md_sectors=md[2], n=len(times),
                       gaps_ms=[times[math.ceil(p*len(times)/100)-1]/1e6 for p in (50,95,99,100)])
            if kind in counts:
                stop = next(z[1:] for z in records[i+1:] if z[0] == kind)
                d = [(int(v)-int(u)) % 2**32 for u, v in zip(counts[kind], stop, strict=True)]
                res['diag'] = dict(zip(header, d, strict=True))
            if http:
                res.update(light=variant, header_B=first)
                if mode != 'early':
                    need(size_mib == 8 and len(times) == 128, 'GET')
                    if 'diag' in res:
                        need(res['diag']['socket_B'] == amount, 'socket')
            else:
                calls = delta('RPC', 1)[7]
                payload = delta('IO', 1)[0]
                res.update(config_KiB=size, negotiated_B=block, READ=calls, nfs_B=payload,
                           client_ns=last, client_step_B=M if mode == 'stream' else amount//len(times),
                           devices=[delta(z)[:3] for z in ('B', 'C')],
                           mem_available_KiB=[int(a[1]) for a in values['MEM']])
                if not mode.startswith('peer'):
                    need(calls*block >= payload and payload == amount, f'{name} {mode} N{size} bytes {payload}')
            if window:
                k = ('BD' if 'B' in name else 'AC')[(128,256).index(window)]
                need(block == 262144, 'N256')
                res.update(arm=k, ra_KiB=window, slots=64 if 'B' in name else 16)
                if not mode.startswith('peer'):
                    for irq in ('66','67'):
                        ticks0 = next(z[2] for z in reversed(records[:i]) if z[:2]==['IRQ',irq])
                        ticks1 = next(z[2] for z in records[i:] if z[:2]==['IRQ',irq])
                        res['sym'+irq] = int(ticks1)-int(ticks0)
                    res['member_reads'] = sum(dev[0] for dev in res['devices'])
                    res['member_sectors'] = sum(dev[2] for dev in res['devices'])
            result.append(res)
    need(restored and result, name)
    if name == 'write':
        need(len(writes) == 2, 'rw')
    if name.startswith('ra'):
        need(['RA-INITIAL','128'] in records and ['RA-RESTORED','128'] in records, 'RA rollback')
        need([r['arm'] for r in result] == list(name[2]*4+name[3]*4), 'order')
        need([r['mode'] for r in result] == ['cold','stream','peer1','peer2']*2, 'profiles')
    guards = []
    if name == 'veto64':
        for i, record in enumerate(records):
            if record[0] != 'LIMIT':
                continue
            limit = int(record[1])
            before, after = [r[1:] for r in records[i:] if r[0] == 'sendfile'][:2]
            events = dict(zip(header, diff(before, after), strict=True))
            allowed = limit == M
            need(events['fresh']==1 and events['socket_calls']==9 and
                 events['wide']==2*allowed and events['reads']==(3 if allowed else 9)
                 and events['slots']==(144 if allowed else 48), 'ring')
            explicit = [list(map(int,r[1:])) for r in records[i:] if r[0]=='EXPLICIT'][:2]
            need(explicit == [[65536,65536,65536,4], [262144,262144,262144,1]
                 if allowed else [262144,-1,65536,4]], 'explicit')
            guards.append(dict(limit_B=limit, explicit=explicit, diag=events))
        need(len(guards)==records.count(['GUARD-OK'])==2, 'fallback')
    return dict(doses=result, sync=writes, guards=guards)


def render(result):
    return json.dumps(result, indent=2, sort_keys=True)+'\n'


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--extract', type=Path, help='private directory')
    cli.add_argument('--out', type=Path)
    args = cli.parse_args()
    if args.extract:
        need(args.out and not args.out.exists(), 'new destination required')
        data = extract(args.extract)
        args.out.mkdir(parents=True)
        (args.out/'records.json').write_text(json.dumps(data, sort_keys=True)+'\n')
    else:
        data = json.loads((E/'records.json').read_bytes())
    need(set(data['runs']) == set(RUNS), 'matrix')
    report = {name:reduce_run(name, data['runs'][name]) for name in RUNS}
    for slots, reads in [(16,[160,129]),(32,[96,65]),(64,[64,33]),(128,[33,33])]:
        doses = report[f'ctrl{slots}']['doses']
        http = [d['diag'] for d in doses if 'light' in d and d['mode']=='cold']
        need([d['reads'] for d in http] == reads, 'HTTP ring')
        need([d['socket_calls'] for d in http] == [160,129], 'HTTP calls')
        need([d['msg_more'] for d in http] == [127,96], 'MSG_MORE')
        n = next(d for d in doses if d.get('config_KiB')==256 and d['mode']=='cold')
        need(n['READ']==32 and n['diag']['reads']==max(32,2048//slots), 'N256')
    for name in ('raAC','raDB','raBD','raCA'):
        kernel = 't2' if 'B' in name else 't1'
        need(data['runs'][name]['boot'] == data['runs'][kernel]['boot'], 'kernel pair')
        for d in report[name]['doses']:
            if d['mode'] == 'stream':
                need(d['MiB']==264 and d['md_sectors']==d['member_sectors']
                     and d['sym67']>0 and d['n']==33, 'stream accounting')
    source = json.loads((Path(__file__).parent/'tx/ctrl64.json').read_text())
    need(source['console_sha256']==data['runs']['ctrl64']['pins']['console'], 'pin')
    need(report['ctrl64']['doses'][-1]['diag']=={
        k:v-source['before'][k] for k,v in source['after'].items()}, 'TX input')
    if args.extract:
        (args.out/'results.json').write_text(render(report))
    else:
        need(render(report) == (E/'results.json').read_text(), 'different reduction')
        print(len(report), 'boots,', sum(len(x['doses']) for x in report.values()), 'reads + 2 writes')


if __name__ == '__main__':
    main()
