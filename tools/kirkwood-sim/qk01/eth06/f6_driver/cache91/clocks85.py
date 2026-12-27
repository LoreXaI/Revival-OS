# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only archived clock controls. Do not mix the excluded pair with the four accepted windows."""
from collections import Counter
import hashlib
import json
from math import gcd
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from eth06.f25.sim.decoder.poll_decode import capture


def reduce(root):
    rows = []
    for pos, part, role in [(2,2,'tx-single'), (6,4,'rx-single'), (7,4,'f25-rx-single'),
                            (11,6,'rx-pair'), (15,6,'tx-pair')]:
        session = root/f'eth06-t0-85-val-r{part}'
        bank = session/(session.name+'-t0-'+role)/'capture'
        manifest = (session/'manifest.json').read_bytes()
        files = json.loads(manifest)
        for f in [bank/'t0.txt',bank/'poll.bin']:
            if files[str(f.relative_to(session))] != hashlib.sha256(f.read_bytes()).hexdigest():
                raise ValueError(f.name)
        data = capture((bank/'t0.txt').read_bytes().decode('ascii'),(bank/'poll.bin').read_bytes(),256,False)
        if data['stride'] != 97 or data['lost']:
            raise ValueError('coverage')
        stamp = [poll[k] for poll in data['polls']
                 for k in ('entry_ns','request_ns','result_ns','rearm_ns','tail_ns','body_return_ns')
                 if poll[k] is not None]
        rows.append(dict(position=pos, included=pos!=15, role=role,
                         manifest_sha256=hashlib.sha256(manifest).hexdigest(),
                         bank_sha256=data['stream_sha256'], metadata_sha256=data['page_sha256'],
                         saved=data['saved'], total_polls=data['seen'],
                         timestamp_count=len(stamp), grid_gcd_ns=gcd(*(n-stamp[0] for n in stamp)),
                         pair_ns=Counter(p['clock_pair_delta_ns'] for p in data['polls'])))
    return dict(schema='eth06-clock85-v1',fit_allowed=False,rows=rows,
                source='TS-419P+ T0 85, t0_finish, consecutive ktime_get_ns calls, stride 97',
                limits='Elapsed spacing, includes interference. #15 excluded for pacing. No CPU cycles.')


if __name__ == '__main__':
    print(json.dumps(reduce(Path(sys.argv[1])),indent=2,sort_keys=True))
