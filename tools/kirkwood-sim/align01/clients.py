# SPDX-License-Identifier: GPL-3.0-or-later
"""Native-client bounds, not a reconstruction of clients lacking wire traces."""
from itertools import product
import json
from .smb import CPU
from .engine import Engine,case,tick
from .challenge import scale
from .search import rounded
from read04.first import require

def cap(profile,size,available):
    # KiB. Only the multi-credit size decision of Linux smb2_wait_mtu_credits.
    if not available:
        return 0
    if profile=='linux':
        return min(size,64*max(1,available-8))
    if profile=='generic':
        return min(size,64*available)
    raise ValueError(profile)

def clients(e,c):
    out={}
    for profile in ('linux','generic'):
        rows=[]
        for req,credits,limit in product([64,128,256,512,1024,2048,4096,8192],[8,16,64,256,8192],[1,2,4,8]):
            # Homogeneous full-sized work before credits recycle. A tail with a
            # different subread size is excluded from this synchronous batch.
            allowed=cap(profile,req,credits)
            unit=1 << (allowed.bit_length()-1)
            q=min(limit,max(1,(credits-(8 if profile=='linux' else 0))//(unit//64)))
            require(unit*q<=credits*64,'overdraft')
            for auth,cpu in CPU.items():
                args=dict(rpc=unit//64,depth=q,workers=1,prep=round(cpu*62500),
                          wire=tick(110),media=tick(c['scale']),message=1)
                # First process the entire protected response, then submit it.
                # CPU time is the worker scale. Kernel and protocol costs outside
                # that observation are intentionally excluded from this bound.
                y=e([case(**args,hot=1),case(**args,width=2),case(**args),case(**args,tail=6)])
                rows.append([req,credits,limit,auth,allowed,unit,q,q*unit,264*1024//unit,
                             *rounded(264e9/y[:,0]),*rounded(y[:,2]/1e6)])
        out[profile]=rows
    return dict(columns='target_KiB available max_depth protection allowed_KiB effective_KiB depth exposure_KiB ops '
                        'warm_MiB_s native128 G512 E384 p99warm_ms p99native p99G p99E',rows=out)

if __name__=='__main__':
    print(json.dumps(clients(Engine(),scale()),sort_keys=True,separators=(',',':')))
