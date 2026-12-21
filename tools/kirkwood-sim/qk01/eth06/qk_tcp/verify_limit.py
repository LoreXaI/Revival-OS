# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline review of synthetic, anonymous QK-W02 experiments."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
if __package__:
    from .verify_window import check, verify_data
else:
    from verify_window import check, verify_data

PLAN = '1cbd7a3c0c855c7dfbf3cabcbb17bc04c8bd3501fea167957f94e7d3bc0e6ec6'
ROOT = Path(__file__).parent
BASE = ROOT/'probe_window.py'
LIMIT = ROOT/'window_limit.py'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_arm(case, sample, *, plan_digest=PLAN, runner_digest=None):
    link, data = sample['link'], sample['result']
    w = case['advertised_B']
    check(link['id']==case['id'] and link['advertised_B']==w and
          link['source_kind']=='emulated' and not link['fit_allowed'], 'arm')
    check(link['plan_sha256']==plan_digest and link['runner_sha256']==(runner_digest or digest(LIMIT)), 'pins')
    verify_data(data, sample['geometry'], BASE, window=w)
    shape=data['shape']
    peer,server=shape['syn']
    check(data['mtu_B']==1488 and peer['raw_window']==w and peer['direction']=='rx'
          and not peer['ack'] and server['direction']=='tx' and server['ack']
          and peer['advertised_mss']==1460 and server['advertised_mss']==1448
          and all(not x['timestamp'] and x['scale'] is None and not x['sack_permitted']
                  for x in shape['syn']), 'options')
    check(link['counters']==dict(syn=1,ack=shape['client_acks']) and
          shape['min_window_B']==shape['max_window_B']==w, 'advertisement')
    header,=shape['tx_data_headers']
    check(header['tcp_B']==header['ip_B']==20 and not header['timestamp'],'headers')
    first, all_cuts = [], Counter()
    for r in data['reads'][:-1]:
        check(max(r['tcp_payload_B'])==1448, 'effective MSS')
        cuts=[]
        for s in r['short_segments']:
            check(s['window_B']==w, 'preceding advertisement')
            if s['end_B']<r['direct_tcp_B']:
                cuts.append((s['end_B'],s['size_B'],s['space_after_B']))
        first.append(cuts[0][0] if cuts else None)
        all_cuts.update(cuts)
    def describe(end, short, remaining, n):
        # Space is ACK + W - end, all relative to this response.
        ack = end + remaining - w
        blocks, residue = divmod(ack,1448)
        return dict(end_B=end, size_B=short, space_after_B=remaining, n=n,
                    last_ack_relative_B=ack, ack_full_blocks=blocks,
                    ack_remainder_B=residue, at_visible_right_edge=(remaining==0))
    return dict(id=case['id'], window_B=w, acks=shape['client_acks'], first_end_B=first,
                at_window=first.count(w), fixed=first.count(65535), absent=first.count(None),
                internal=[describe(e,z,r,n)
                          for (e,z,r),n in sorted(all_cuts.items())])


def decision(runs):
    a,b,c,d=runs
    if min(a['fixed'],d['fixed'])<8:
        return 'controls_unstable'
    if min(b['at_window'],c['at_window'])>=8:
        return 'tracking'
    if min(b['fixed'],c['fixed'])>=8:
        return 'unchanged'
    return 'mixed'


def review(plan_path, sample):
    check(digest(plan_path)==PLAN,'plan')
    plan=json.loads(plan_path.read_bytes())
    check(digest(BASE)==plan['base_runner_sha256'],'base')
    runs=[]
    keys=('images','service','samba','qk_inputs','libraries','scenario','driver','runner')
    check(sorted(sample)==list('abcd'),'cases')
    for case in plan['runs']:
        data=sample[case['id']]
        check(all(data['result'][k]==sample['a']['result'][k] for k in keys),'setup drift')
        runs.append(check_arm(case, data))
    return dict(plan_sha256=PLAN, source_kind='emulated', fit_allowed=False,
                verdict=decision(runs), runs=runs)


def pack(src):
    return {tag:{name:json.loads((src/tag/(name+'.json')).read_bytes())
                 for name in ('link','result','geometry')} for tag in 'abcd'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('archive',type=Path)
    parser.add_argument('--pack',type=Path)
    args=parser.parse_args()
    sample=pack(args.pack) if args.pack else json.loads(gzip.decompress(args.archive.read_bytes()))
    result=review(args.plan,sample)
    if args.pack:
        raw=json.dumps(sample,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
        with args.archive.open('xb') as f:
            f.write(gzip.compress(raw,mtime=0))
    print(json.dumps(result,sort_keys=True,separators=(',',':')))


if __name__=='__main__':
    main()
