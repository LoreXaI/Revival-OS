# SPDX-License-Identifier: GPL-3.0-or-later
"""GROW-FINAL-02. Repeat md.md serially with growfinal.native_md and NG NE.

Reuse the guest, fault delivery and all MD checks from GF01. The PLX window
selects BIO by first page and GROW by trigger. The fixture has a break in
the ext4 block map at page 4096, halfway through the first visible grant.
"""
import json
from pathlib import Path
import sys
from . import md

CASES=('NG','NE')


def geometry(mode,events):
    tail={'NG':32,'NE':64}[mode]
    grants=[[base-tail,base,base+128-tail] for base in range(4032,4864,128)]
    bio=[[4032,64],[4096,64]]+[[base,128] for base in range(4160,4864,128)]
    starts=[c for e,a,b,c in events if e=='bio']
    md.require(len(starts)==len(bio) and starts[0]+64*8!=starts[1],'split extent')
    return grants,bio


def reduce(out,mode):
    result=md.reduce(out,mode,geometry)
    text=(out/'run/fault0/console').read_bytes().decode().replace('\r','')
    for phase in ('healthy','restored'):
        body=text.split(f'GF-BEGIN {phase}\n')[1].split('GF-END')[0]
        result['checks']['buffered'][phase]['bio_sectors']=[
            int(line.split()[-1]) for line in body.splitlines() if line.startswith('PLX ') and ' bio ' in line]
    return result


if __name__=='__main__':
    if sys.argv[1]=='boot':
        md.require(sys.argv[5] in CASES,'case')
        md.boot(*(Path(s).resolve() for s in sys.argv[2:5]),sys.argv[5])
    elif sys.argv[1]=='report':
        top=Path(sys.argv[2])
        print(json.dumps(dict(profile='ARM926 Virtio-SCSI MD 1.0 LDMIA-U',module=md.MOD,note=md.NOTE,
                              observations={k:reduce(top/k,k) for k in CASES}),
                         indent=2,sort_keys=True))
    else:
        raise ValueError('boot or report')
