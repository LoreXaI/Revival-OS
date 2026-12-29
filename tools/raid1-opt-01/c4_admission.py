#!/usr/bin/env python3
"""Replay exclusions before the clean-publication passive observer, C4 only."""
import json
from hashlib import sha256
from pathlib import Path
import sys

from custody import verify, idle, need

PINS = [
    'dfb57ef4bd435152a1884115f27876222e33583db87c011cdd06d34e307e3f20',
    'd3599b13f4911c7202651889aaadd9f73431de78061a80af771b9375f4c866c1',
    '56031120e15081692fc5dae7f839c889b77d29011c8746bd6ba3b6d4d803b72f',
    '5d086a20820c05c7ca2caf6c80a7522851a98b15315838337fd6e794a5106ea1',
]


def collect(b):
    roots = [b/'solo-C4'/('raid1-opt-01-c4-solo-0'+str(n)) for n in range(1,4)]
    roots.append(b/'raid1-opt-01-c4-mixed-01')
    reports = []
    for i,(root,pin) in enumerate(zip(roots,PINS,strict=True)):
        record = dict(id=root.name,manifest=pin,files=verify(root,pin))
        result = json.loads((root/'result.json').read_bytes())
        need(not result.get('timing_eligible') and not (root/(root.name+'-smb')).exists(),
             'no eligible run or GET')
        if i==0:
            release = (root.parent/'solo-01-scope-close.txt').read_bytes()
            record['release_sha256']=sha256(release).hexdigest()
            need(record['release_sha256']=='22b4c61485b454cfb209424c46296fbdbfce96b91b32a8365bc7fa685e2c803c'
                 and release.endswith(b'scope released\n') and not (root/'events').exists(),
                 'prearm cleanup')
            rc = json.loads((root/'idle-before.clock.json').read_bytes())['rc']
            need(rc==53, 'idle opening')
            record.update(rc=rc, custody_started=False)
        else:
            need(result['remote_cleanup_verified'], 'native release')
            phases = (root/'events').read_text().splitlines()
            need(phases[-1].endswith(' cancelled_verified'), 'cancellation')
            need((root/'events').read_bytes()==b''.join(x.split(b' ',1)[1] for x in
                 (root/'events.pc').read_bytes().splitlines(keepends=True)), 'event mirror')
            ticks = {row.split()[0]:int(row.split()[1]) for row in phases}
            need(list(ticks.values())==sorted(ticks.values()),'event order')
            record.update(custody_started=True,ms_from_ack={k:v-ticks['ACK'] for k,v in ticks.items()},
                          post_idle_samples=len(idle(root,'after')))
            if i==2:
                frame = json.loads((root/'check.jsonl').read_bytes())
                rc = json.loads((root/'check.clock.json').read_bytes())['rc']
                need(rc==114 and frame['sync_action']=='check' and frame['guard_verified'], 'one sample')
                record.update(rc=rc,valid_samples=1)
            else:
                reason = 'owned owned-state' if i==1 else 'settling storage-gate-replaced'
                need(reason in (root/'hooks.log').read_text().splitlines(), 'veto')
                record.update(hook=reason)
        reports.append(record)
    return reports


if __name__=='__main__':
    print(json.dumps(collect(Path(sys.argv[1])),indent=2,sort_keys=True))
