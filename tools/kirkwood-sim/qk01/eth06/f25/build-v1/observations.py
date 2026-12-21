# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate a console excerpt and account for guest allocator state."""
import json
from pathlib import Path
import sys
from objects import require,sha

CAP = (4096,16384,32768,65536)
PHASE = ('off','prepared','armed','frozen','released','settled')
COLS = ('free_kib','available_kib','vmalloc_kib','slab_kib','pcp_pages',
        'pcp_high_pages','pgalloc','pgfree')


def reduce_lines(lines):
    steady=len(lines)==39
    caps=(32768,)*6 if steady else CAP
    checks,negative=(1113,163) if steady else (763,111)
    expected=[(n,s) for n in caps for s in PHASE]+[(0,'idle')]
    require(len(lines)==len(expected)+2 and lines[-2:]==[f'F25_OK {checks} {negative}','F25_EXIT 0'],'incomplete')
    rows={}
    prev=None
    for i,(line,(n,phase)) in enumerate(zip(lines,expected)):
        fields=line.split()
        require(fields[:3]==['F25_MEM',str(n),phase] and len(fields)==11,'sequence')
        require(all(v.isdecimal() for v in fields[3:]),'counter')
        sample=dict(zip(COLS,map(int,fields[3:])))
        require(prev is None or all(prev[k]<=sample[k] for k in ('pgalloc','pgfree')),'monotonic')
        prev=sample
        rows.setdefault(i//len(PHASE),{})[phase]=sample
    series=[]
    for i,n in enumerate(caps):
        r=rows[i]
        payload=n*2*(184+32)//1024
        increase=r['prepared']['vmalloc_kib']-r['off']['vmalloc_kib']
        released=r['released']['pgfree']-r['frozen']['pgfree']
        require(increase>=payload,'vmalloc extent')
        require(all(r[s]['vmalloc_kib']==r['off']['vmalloc_kib'] for s in ('released','settled')),'residual')
        require(all(r[s]['vmalloc_kib']==r['prepared']['vmalloc_kib'] for s in ('armed','frozen')),'frozen')
        alloc_delta=r['settled']['pgalloc']-r['off']['pgalloc']
        free_delta=r['settled']['pgfree']-r['off']['pgfree']
        series.append(dict(cycle=i+1,warmup=(steady and i==0),capacity=n,
            pgalloc_delta=alloc_delta,pgfree_delta=free_delta,net_pages=alloc_delta-free_delta,
            payload_kib=payload,vmalloc_growth_kib=increase,
            overhead_kib=increase-payload,pgfree_in_release_pages=released,
            pgfree_matches_guest_vmalloc=4*released==increase))
    initial=rows[0]['off']
    delta={k:rows[len(caps)]['idle'][k]-initial[k] for k in COLS}
    delta['free_plus_pcp_kib']=delta['free_kib']+4*delta['pcp_pages']
    delta['allocation_net_kib']=4*(delta['pgalloc']-delta['pgfree'])
    warm=rows[0]['settled'] if steady else initial
    final=rows[len(caps)]['idle']
    change=(final['pgalloc']-final['pgfree'])-(warm['pgalloc']-warm['pgfree'])
    return dict(scenario='constant' if steady else 'sizes',postwarmup_net_kib=change*4 if steady else None,
                schema='guest-f25-ram-v1',booted=True,platform='VersatilePB ARM926 256 MiB UP',
                traffic=False,disks=False,physical=False,fit_allowed=False,
                checks=checks,refusals=negative,page_bytes=4096,capacities=series,
                idle_minus_initial=delta,observations=lines)


def parse(run):
    con=run/'console.txt'
    raw=con.read_text()
    require('CPU: ARM926' in raw and 'reboot: Restarting system' in raw,'platform')
    require(not any(mark in raw for mark in ('Kernel panic','BUG:','WARNING:','Oops:','Out of memory:','F25_FAIL')),'failure')
    result=reduce_lines([s for s in raw.splitlines() if s.startswith('F25_')])
    result['input_sha256']={name:sha(run/name) for name in
                  ['console.txt','init','busybox','guest-exit','check','image.cpio.gz']
                  if (run/name).is_file()}
    return result


if __name__=='__main__':
    source=Path(sys.argv[1])
    if source.is_file():
        sealed=json.loads(source.read_text())
        sealed.pop('input_sha256')
        require(reduce_lines(sealed['observations'])==sealed,'replay')
        print('PASS')
    else:
        print(json.dumps(parse(source),sort_keys=True,indent=2))
