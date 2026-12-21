# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only the anonymous QK-SMB-overlap receipt, script and QK input manifest."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify(result, runner, inputs):
    d=json.loads(result.read_bytes())
    check(d['id']=='QK-SMB-overlap' and d['source_kind']=='emulated' and not d['fit_allowed'],'scope')
    check(d['runner']==sha256(runner.read_bytes()).hexdigest() and
          d['qk_inputs']==sha256(inputs.read_bytes()).hexdigest(), 'source')
    pins=json.loads(inputs.read_bytes())['sha256']
    check(d['images']=={k:pins[k] for k in ('dtb','dtc','kernel','qemu','root')},'images')
    s=d['service']
    check(all(d[k] is True for k in ('closed','base_verified','released')), 'closure')
    check(all(s[k] is True for k in ('synthetic_template','same_inode','encrypted',
                                       'signing_required','restored')), 'guards')
    check(s['dialect']=='SMB3.1.1' and d['samba']=='4.22.11', 'versions')
    check((s['authenticated_uid'],s['file_uid'],s['file_gid'],s['file_mode'],
           s['directory_mode'])==(1000,37,37,'0600','0700'), 'identity')
    check(s['hashes']['effective_config']=='f6b389bed3e01c4b82a104cf9b54ce02332e60556ce6d0b06b6b96e8d63425d8',
          'configuration')
    expected=[('parentwrite','create','A'),('childread','get','A'),('childread','update',None),
              ('parentwrite','update','B'),('childread','get','B'),('parentread','get','B'),
              ('parentread','update',None),('childwrite','update','C'),('parentread','get','C'),
              ('parentwrite','get','C'),('data','get',None),('childwrite','get','C')]
    for row,(share,op,mark) in zip(s['cases'],expected,strict=True):
        want=dict(share=share,operation=op,status='STATUS_ACCESS_DENIED')
        if mark is not None:
            want.update(status='verified',contents_sha256=sha256(mark.encode()+bytes(range(256))*16).hexdigest())
        check(row==want, share+' '+op)
    print('PASS 12 operations, 3 expected refusals, 1 inode, restored')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('result',type=Path)
    parser.add_argument('runner',type=Path)
    parser.add_argument('--inputs',type=Path,default=Path('inputs.json'))
    args=parser.parse_args()
    verify(args.result,args.runner,args.inputs)
