# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the SIM-07B tables without a guest, privileged I/O or NAS."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from sim07.__main__ import encode
from . import raid, ramp, chronology, geometry, tcp, signals, episodes
from .guest.verify import verify as check_guest


def tables():
    for source in (raid, chronology, geometry, tcp, episodes, signals, ramp):
        yield source.__name__.split('.')[-1]+'.json', encode(source.report()).encode()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify',action='store_true')
    mode.add_argument('--out',type=Path,help='new directory for derived tables only')
    args=parser.parse_args()
    base=raid.TARGET
    if args.verify:
        hashes=json.loads((base/'manifest.json').read_bytes())['attachments']
        for name,digest in hashes.items():
            if sha256((base/name).read_bytes()).hexdigest()!=digest:
                raise ValueError('archive mismatch '+name)
    else:
        args.out.mkdir(exist_ok=False)
    rejects=check_guest(json.loads((base/'sim07b-arm926-b05.json').read_bytes()))
    count=0
    for name,payload in tables():
        if args.verify:
            if name not in hashes or payload!=(base/name).read_bytes():
                raise ValueError('replay mismatch '+name)
        else:
            (args.out/name).write_bytes(payload)
        count+=1
    print(f'SIM-07B OK, {count} tables, {rejects} guest negative controls')


if __name__=='__main__':
    main()
