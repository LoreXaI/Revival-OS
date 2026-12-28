#!/usr/bin/env python3
"""Independent offline check of the mixed-window custody chain and wider costs."""
from pathlib import Path
from hashlib import sha256
import json
import argparse

from mixed import need, extract, reduce

SEQUENCE = ['ARMED','GO','ACK','READY','STOP','CANCEL','RELEASE','FINAL']


def verify(root, expected):
    def checked(p):
        need(p.is_file() and not p.is_symlink() and p.parent == root, 'archive component')
        return sha256(p.read_bytes()).hexdigest()

    manifest = root/'manifest.json'
    need(checked(manifest) == expected, 'manifest digest')
    entries = json.loads(manifest.read_bytes())
    for name,pin in entries.items():
        need(checked(root/name) == pin, 'archive digest')
    need(set(entries) == {p.name for p in root.iterdir() if p != manifest and p.is_file()},
         'file not in manifest')
    return len(entries)


def timeline(root):
    raw = (root/'events').read_bytes()
    mirrored = (root/'events.pc').read_bytes().splitlines(keepends=True)
    need(raw == b''.join(s.split(b' ',1)[1] for s in mirrored), 'event mirror')
    rows = [r.split() for r in raw.decode('ascii').splitlines()]
    need([r[0] for r in rows] == SEQUENCE and rows[-1][2:] == ['cancelled_verified'],
         'event sequence')
    ms = [int(r[1]) for r in rows]
    need(ms == sorted(ms) and ms[3]-ms[2] >= 35000 and ms[4]-ms[1] < 210000,
         'custody chronology')
    return dict(zip(SEQUENCE,[t-ms[0] for t in ms],strict=True))


def idle(root, side):
    data = (root/('idle-'+side+'.jsonl')).read_bytes()
    pair = list(map(json.loads,data.splitlines()))
    need(len(pair) == 2,'idle pair')
    for f in pair:
        need(f['coherent'] and f['guard_verified'] and f['sync_action'] == 'idle' and
             f['smb_nfs_connections']==[0,0] and f['forced_shutdown']==f['ext4_errors']==
             f['degraded']==f['mismatch_cnt']==0, 'idle state')
    return pair


def summary(root,pin):
    n = verify(root,pin)
    ctrl = json.loads((root/'controller.json').read_bytes())
    need(ctrl['valid'] and ctrl['app_terminated'] and ctrl['final']=='cancelled_verified'
         and ctrl['status']==0 and not ctrl['issues'], 'controller')
    child = root/(root.name+'-smb')
    m = verify(child, ctrl['measurement']['manifest_sha256'])
    data = extract(child)
    prior = idle(root,'before')
    after = idle(root,'after')
    frames = [json.loads((child/(side+'-active96.jsonl')).read_bytes())
              for side in ('before','client-before','client-after','after')]
    chain = prior+frames+after
    def identity(f):
        return f['boot_sha256'],f['array_diskseq'],[m['diskseq'] for m in f['members']]
    need(all(identity(f)==identity(prior[0]) for f in chain),'identity across phases')
    need(all(a['uptime_end'] <= b['uptime'] for a,b in zip(chain,chain[1:])), 'phase ordering')
    def edge(f):
        return dict(start_s=f['uptime'],end_s=f['uptime_end'],cpu=f['cpu'][:8],
                    temperatures_C=[m['temperature_c'] for m in f['members']],
                    md_written_sectors=f['array_stat'][6],
                    member_written_sectors=[m['stat'][6] for m in f['members']])
    return dict(parent_sha256=pin, child_sha256=ctrl['measurement']['manifest_sha256'],
                files=[n,m], ms_from_armed=timeline(root), edges=[edge(f) for f in chain],
                data=data, result=reduce(data))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('sha256')
    args = cli.parse_args()
    print(json.dumps(summary(args.archive,args.sha256),sort_keys=True,indent=2))
