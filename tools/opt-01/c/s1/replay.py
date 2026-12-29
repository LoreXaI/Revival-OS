# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the public evidence without network, compiler or test hardware."""
import hashlib
import json
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
NAMES = ['REF','CTR','REG','U1','U4','U8']

def check(ok, where):
    if not ok:
        raise ValueError(where)

def replay(data, pins):
    check(set(data['samples']) == set(NAMES), 'profiles')
    costs = {k: [] for k in NAMES}
    check(len(data['fill']) == 36, 'timing count')
    for idx, row in enumerate(data['fill']):
        turn, j = divmod(idx, 6)
        name = (NAMES if turn % 2 == 0 else NAMES[::-1])[j]
        check([row[k] for k in ('variant','order','case','lots','blocks','unused')] ==
              [name,str(turn+1),'get49','441','3211558','0'], 'timing order')
        ns = int(row['cpu_ns'])
        check(ns > 0, 'clock')
        costs[name].append(ns)
    result = {}
    blocks = 49 * ((2**20 + 80 + 15)//16 + 1)
    lots = 49 * ((blocks//49 + 7679)//7680)
    for name in NAMES:
        s = data['samples'][name]
        check(s['sha256'] == pins[name], name+' hashes')
        check(s['suite'] == 'arm926,nettle,122880,2,30,19,6,122864,8388687,8388688,122912,192',
              name+' suite')
        check(s['layout'] == 'layout,2511', name+' layouts')
        calls = blocks if name=='REF' else lots
        kind,n,b,c,t = s['count'].split(',')
        check(kind=='get49' and (int(n),int(b),int(c))==(lots,blocks,calls) and int(t)>0, name+' calls')
        check(len(s['tx'])==2, name+' orders')
        cpu, oracle = [], []
        for series in s['tx']:
            check(len(series)==49, name+' tx length')
            for i, row in enumerate(series,1):
                check(row[0]==i and min(row[1:3])>0 and row[3:]==[9,9,122816,122912], name+' tx fields')
            cpu.append(sum(a[1] for a in series)/1e6)
            oracle.append(sum(a[2] for a in series)/1e6)
        result[name] = dict(fill_median_ms=statistics.median(costs[name])/1e6,
                            calls=calls, tx_ms=cpu, oracle_ms=oracle)
    for row in result.values():
        row['delta_pct'] = [100*(t/b-1) for t,b in zip(row['tx_ms'],result['REF']['tx_ms'])]
    return result

def main():
    for line in (HERE/'SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ')
        check(name == Path(name).name and hashlib.sha256((HERE/name).read_bytes()).hexdigest()==expected,name)
    file = Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'dataset.json'
    result = replay(json.loads(file.read_text()),json.loads((HERE/'manifest.json').read_text())['artifacts'])
    print('PASS 6 profiles, 15066 layouts, 588 tx_read')
    for name,row in result.items():
        print(name, row['calls'], *(round(x,3) for x in [row['fill_median_ms'], *row['tx_ms'], *row['delta_pct']]))
if __name__ == '__main__':
    main()
