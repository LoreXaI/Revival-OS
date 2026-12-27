# SPDX-License-Identifier: GPL-3.0-or-later
"""One-shot scoring interface for the OFF-policy (000/000), T0-on validation only."""
import json
from itertools import product
from . import f6_cal89, f6_layout
from .f5_84.freeze import pack, digest, SPLITS
from .f5_84.validation import score, validate_plan
from .sustained import require

ORDER = ['tx-single','rx-single','rx-pair','tx-pair']
MOTHER = 'eth06-t0-89-val'
USB = 'a9cf1df48ca2af6a825d6978c428bae9782f5e3a16b74cbb183eabb4be098b21'
KERNEL = 'e6528b85974e69da6ce315b2fda9e6a9daa4325db0724b5e7d2e5d5992fdcf10'
PREVIOUS = '17c84dd613cc79d99b62825007e5943e71b50e1940ae058bb997e7a8bd1b326d'


def freeze():
    data = f6_cal89.derive()
    profile = dict(kernel_sha256=KERNEL,p1_sha256=USB,boot='fresh, not present in the spent ledger',
        owner='B',target='GE0',modes=['000','000'],GE1='cabled, no payload, peer fixed',
        medium='RAM, P4 RAID1 standby, unchanged member counters',link='1000 full, IPv4, MTU 1500',
        mss_B=1448,write_B=65536,total_MiB=32,total_MiB_s=4,
        pair='2 x 16 MiB at 2 MiB/s each, same GE0, synchronized release, overlap >=0.95',
        T0='v4, bank GE0, stride 97, 256 slots, no losses, F25 off 8 MiB allocated, 64/64/64',
        evidence='integrity, clocks, return, identity, coverage, native guard and release required',
        order=ORDER,scoring='T0 internal counters. No alternate phase selected after observation.',
        comparison='F5 driver32 or poll16 aligned vs scaled. Signed and absolute errors. No fit or promotion.')
    cases = [dict(id=name,metrics={k:dict(point=v['estimate'],baseline=v['reference'])
                for k,v in data['forecast'][name].items()}) for name in ORDER]
    plan = dict(schema='eth06-t0-plan-v1',profile_sha256=digest(pack(profile)),
        units={'irq':'T0 internal IRQ entries', 'polls':'T0 internal poll calls'},
        sessions=[dict(parent='eth06-t0-89-'+suffix,split=split,cases=cases)
                  for suffix,split in SPLITS])
    return dict(schema='eth06-f6-89-v1',fit_allowed=False,promotion=False,
        development_sha256=digest(pack(data)),history_sha256=PREVIOUS,profile=profile,
        validation=validate_plan(plan),active=MOTHER,physical_authorization=False)


def review(raw,pin,commit,observations,history,seen):
    require(digest(raw)==pin and raw==pack(freeze()),'forecast changed')
    require(digest(history)==PREVIOUS,'history changed')
    for key,ids in json.loads(history).items():
        require(set(ids)<=set(seen[key]),'missing history')
    require([s['parent'] for s in observations['sessions']]==[MOTHER],'validation only')
    for s in observations['sessions']:
        require([r['id'] for r in s['cases']]==ORDER,'case order')
    return score(json.loads(raw)['validation'],observations,forecast_sha256=pin,
                 freeze_commit=commit,seen=seen)


def smb():
    profiles = {'direct120':('direct',122880),'iov120':('iov',122880),
                'iov132':('iov',135168),'first128':('iov_first128',131216)}
    result = []
    for (name,(mode,batch)),read,mib in product(profiles.items(),(1024,8192),(49,4097)):
        counts = f6_layout.describe(mode,batch,read,mib)
        windows = [f6_layout.continuity(mode,batch,read,mib,rate,context)
                   for rate in (4,12,16) for context in ('neutral','shared','interruption')]
        result.append(dict(name=name,counts=counts,windows=windows))
    return dict(schema='eth06-smb-89-v1',fit_allowed=False,promotion=False,
        assumptions='S1 Direct, QD1, atomic READ delivery. Same illustrative prices as s1-87-v1.',
        restriction='4097 MiB synthetic. SD1 and isolated storage required before live.',
        profiles=result)
