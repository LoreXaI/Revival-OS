"""Recompute the non-identifying ARM926 summary from private console and raw files."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from statistics import median

from reduce import summary, require


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def samples(path, diag):
    data = path.read_text().replace('\r', '')
    # First TRANSFER is the fixed 64-write workload. A later writev has no CASE.
    parts = re.split(r'^CASE (\w+)\n', data, flags=re.M)
    names = parts[1::2]
    want = ['warm']
    for i in range(1, 6):
        want += [f'off{i}', f'on{i}', f'after{i}'] if diag else [f'c{i}']
    if diag:
        want += ['g1','g2','g4','g8','g32','g64','g127','filter']
        require(data.count('\nPASS negative\n') == 3 and '\nPASS-ALL\n' in data, 'fault suite')
    require(names == want, 'order')
    cases = {}
    for key, body in zip(names, parts[2::2]):
        match = re.search(r'^TRANSFER (\d+) (\d+) (\d+) (\d+)$', body, re.M)
        require(match, key)
        wall, user, system, rss = map(int, match.groups())
        row = dict(wall_ns=wall, user_us=user, system_us=system, cpu_us=user+system,
                   parent_rss_KiB=rss, MiB_s=round(4e9/wall, 3))
        for label in ('intr', 'softirq', 'ctxt', 'MemAvailable', 'VmallocUsed'):
            expr = '^' + label + r':? +(\d+)'
            ends = [re.findall(expr, s, re.M) for s in (body[:match.start()], body[match.end():])]
            require(all(len(x)==1 for x in ends), (key, label))
            a, b = [int(x[0]) for x in ends]
            if label in ('MemAvailable', 'VmallocUsed'):
                row[label+'_KiB'] = [a,b]
            else:
                require(b >= a, label)
                row[label] = b-a
        cases[key] = row
    return cases


def reduce_guest(root):
    controls, off, on = [], [], []
    boots = {}
    for key in ('control','diag','control2'):
        console = root/key/'console'
        table = samples(console, key=='diag')
        pins = dict(re.findall(r'^([\w.-]+) ([a-f0-9]{64})$', (root/(key+'.log')).read_text(), re.M))
        require(len(pins)==7, 'boot inputs')
        boots[key] = dict(console_sha256=digest(console), inputs=pins, cases=table)
        if key == 'diag':
            off = [r for k,r in table.items() if k.startswith(('off','after'))]
            on = [r for k,r in table.items() if k.startswith('on')]
        else:
            controls += [r for k,r in table.items() if k.startswith('c')]
    baseline = boots['control']['inputs']
    require(boots['control2']['inputs']==baseline and
            {k for k,v in boots['diag']['inputs'].items() if baseline.get(k)!=v}=={'zImage'},'comparability')
    traces = {}
    configs = {f'tcp{i}':12 for i in range(1,6)}
    configs.update({f'g{i}':i for i in (1,2,4,8,32,64,127)})
    configs.update(burst=12,filter=12,md=80)
    for name, mask in configs.items():
        port = 45189 if name=='filter' else 45188 if mask&12 else 0
        data = (root/'diag'/(name+'.bin')).read_bytes()
        traces[name] = summary(data,mask,port)
    require(not traces['filter']['records'], 'port control')
    require(len({t['generation'] for t in traces.values()})==len(traces),'generation')
    receipts = re.findall(r'^STOPPED (\d+) (\d+) (\d+)$',
                          (root/'diag'/'console').read_text(), re.M)
    require([tuple(map(int,r)) for r in receipts] ==
            [(v['records'],0,1) for v in traces.values()], 'receipts')
    def med(rows):
        return {k:median(r[k] for r in rows) for k in ('wall_ns','cpu_us','MiB_s','intr','softirq','ctxt')}
    return dict(schema=1, dose_B=4<<20, boots=boots, traces=traces,
                medians=dict(control=med(controls),off=med(off),on=med(on)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    print(json.dumps(reduce_guest(parser.parse_args().archive), indent=2, sort_keys=True))
