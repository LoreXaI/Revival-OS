#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare event fields only at settled, already archived observations."""
from pathlib import Path
import hashlib,json,sys
if not __debug__:raise SystemExit("assertions required")
raw=Path(sys.argv[1]).read_bytes()
archive=json.loads(raw)
replay=json.loads(Path(sys.argv[2]).read_bytes())['scenarios']['match']
d={"sha256":hashlib.sha256(raw).hexdigest(),"fit_allowed":False,"observed":[]}
prior=None
for sample in archive['snapshots']:
    t=str(sample['publication_s'])
    if t not in ('3335','3368','3401') or t==prior: continue
    assert not sample['differences']
    prior=t
    members=[]
    for i,member in enumerate(sample['members']):
        s=replay[t]['roles'][i]
        fields=dict(reads=member['stats'][0],power=member['input_power'],
                    wakes=member['wakes'],cause=member['wake_cause'],
                    activity=member['last_activity'],attr=member['attr_at'],
                    acquired=member['acquisitions'],attempts=member['attempts'],
                    probes_since_start=member['power_probes']-100)
        assert member['power']==member['input_power']
        assert all((s['probes']-3 if k=="probes_since_start" else s[k])==v for k,v in fields.items()),(i,t,fields)
        members.append(fields)
    d['observed'].append(dict(t=int(t),roles=members))
assert [r['t'] for r in d['observed']]==[3335,3368,3401]
print(json.dumps(d,indent=2,sort_keys=True))
