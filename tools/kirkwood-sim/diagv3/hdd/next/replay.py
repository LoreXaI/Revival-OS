# SPDX-License-Identifier: GPL-2.0-or-later
"""Two healthy rotational members. Freeze bytes and front; serialize inside each disk."""
import ctypes
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from diagv3.hdd import overlap
from raid1read.mech.model import duration, M
from core.lab import percentile

HERE = Path(__file__).parent
ORIGIN = 1024*M


def selector(src, tmp, native):
    code = src.read_text()
    if native:
        assert hashlib.sha256(src.read_bytes()).hexdigest() == 'ecbacf2f132297f75130fde5dcd03d97db181f8ab1557c77afc153804efa3615'
    def part(a, b):
        return code[code.index(a):code.index(b, code.index(a))]
    full = ((HERE/'stub.h').read_text() +
            ('static unsigned int hdd_next_kib;\n' if native else '') +
            part('static void update_read_sectors(', 'static int choose_first_rdev(') +
            part('static bool is_sequential(', 'static bool rdev_readable(') +
            part('struct read_balance_ctl {', '/*\n * This routine returns') +
            (HERE/'wrapper.c').read_text())
    out = Path(tmp)/('n.so' if native else 'h.so')
    subprocess.run(['cc','-O2','-fPIC','-shared','-Wall','-Werror','-xc','-','-o',out],
                   input=full, text=True, check=True)
    return ctypes.CDLL(str(out))


def checks(n, h):
    def pattern(m, step, rot=0, opt=0, degraded=0):
        m.reset(step, rot, opt, degraded)
        return [m.issue(2*(ORIGIN+128*i),256,0,-1) for i in range(8)]
    assert pattern(n,0)==pattern(h,0)==pattern(h,123)==pattern(h,128,0,0,1)==[0]*8
    assert pattern(n,0,1,256)==pattern(h,128,1,256)==pattern(h,256)==[0,0,1,1,1,1,1,1]
    assert pattern(n,0,1,0)==[0]*8
    h.reset(128,0,0,0)
    assert h.issue(2048,256,0,-1)==0 and h.issue(2304,256,0,1)==0
    h.reset(128,0,0,0)
    assert h.issue(2048,256,0,-1)==0 and h.done(0,2304)==0
    assert h.issue(2304,256,0,-1)==1  # change even if both disks were idle


def run(sel, policy, budget, cost, rates, threshold=4096, *, start=16640, cmd=128, gap=0, stop=264*M):
    # Simultaneous, complete grants and drained between grants, as fronts/order_model.
    # GROW512 uses 128 KiB up to 4160 pages (first local window), then 512 KiB.
    sel.reset(threshold if policy=='next' else 0,0,0,0)
    pos = now = changes = jumps = 0
    last = [None,None]
    prev = None
    data, marks, count = [], [], [0,0]
    seeks = []
    while pos < 264*M:
        width = min(128,start-pos) if pos < start else (budget if pos < stop else 128)
        width = min(width,264*M-pos)
        step = min(cmd,width)
        assert width % step == 0
        items = list(range(pos,pos+width,step))
        if policy=='inter' and width >= 4*step:
            q = width//4
            items.sort(key=lambda i: ([0,2,1,3][(i-pos)//q],i))
        queues = [now,now]
        complete = []
        for off in items:
            lba = ORIGIN+off+(off//M)*gap
            d = sel.issue(lba*2,step*2,threshold if policy=='rr' else 0,-1)
            assert d in (0,1)
            if prev is not None and d != prev:
                changes += 1
            prev = d
            count[d] += step
            jump = last[d] is not None and last[d] != lba
            jumps += jump
            last[d] = lba+step
            a = queues[d]+50000+jump*cost*10**6
            if jump and cost:
                seeks.append((d,a-cost*10**6,a))
            b = a+duration(step,rates[d])
            queues[d] = b
            data.append((d,a,b))
            complete.append((b,d,(lba+step)*2))
        for _,d,end in sorted(complete):
            assert sel.done(d,end)>=0
        now = max(queues)
        marks.append(now)
        pos += width
    assert sum(count)==264*M
    both = overlap(data,now)['both_ns']
    # Each seek may overlap real bytes on the other member. Two simultaneous
    # seeks do not hide behind useful data. Do not double count either.
    hidden = 0
    for disk in (0,1):
        intervals = [x for x in seeks if x[0]==disk]+[x for x in data if x[0]!=disk]
        hidden += overlap(intervals,now)['both_ns']
    outside = now-overlap(data,now)['union_ns']
    assert 0<=hidden<=jumps*cost*10**6
    assert now==sum(b-a for _,a,b in data)-both+outside
    return [round(now/1e6,3),round(both/1e6,3),changes,jumps,count[1],
            round(percentile([b-a for a,b in zip([0]+marks,marks)],99)/1e6,3),
            jumps*cost,round(hidden/1e6,3),round(outside/1e6,3)]


def history(n,h):
    # The observer captured its snapshot just after choice. Do not feed stale
    # pending counts into a trajectory that has already diverged.
    src=HERE.parents[4]/'wiki/docs/testing/evidence/diag-v3/v2/events.json'
    rows=[]
    for i,order in enumerate(json.loads(src.read_bytes())['orders']):
        for r in order['runs']:
            if r['region'] or r['mode']!='single':
                continue
            events=[e for e in r['events'] if e[1]==1]
            for step in (256,512,4096):
                n.reset(0,0,0,0)
                h.reset(step,0,0,0)
                result=dict(order=i,md=r['md'],step=step,total=len(events),first=None)
                for j,(_,_,x,size,d,_,_,*state) in enumerate(events):
                    n.snapshot(*state)
                    h.snapshot(*state)
                    if n.issue(x,size,0,-1)!=d:
                        result['stale']=j
                        break
                    other=h.issue(x,size,0,-1)
                    if other!=d:
                        result['first']=dict(index=j,lba=x,sectors=size,original=d,
                                             new=other,pending=state[-2:])
                        break
                rows.append(result)
    return dict(sha256=hashlib.sha256(src.read_bytes()).hexdigest(),rows=rows)


def suite(src,tmp):
    n = selector(src/'native/raid1.c',tmp,True)
    h = selector(src/'next/raid1.c',tmp,False)
    checks(n,h)
    res = {}
    for budget,start,cmd,gap in [(512,16640,128,0),(512,16896,128,0),(512,26240,128,0),(512,0,512,0),(512,16640,512,0),(512,16640,128,3072),
                                 (512,0,128,0),(1024,0,128,0),(8192,0,128,0)]:
        for rates in [(80,80),(80,40)]:
            for cost in (0,2,10):
                key = f'{budget}-{start}-{cmd}-{gap}-{rates[1]}-{cost}'
                rows = {}
                for mode in ('native','next','rr','inter'):
                    for threshold in ((128,256,512,1024,4096) if mode in ('next','rr') else (4096,)):
                        label = mode+(str(threshold) if mode in ('next','rr') else '')
                        rows[label] = run(h if mode=='next' else n,mode,budget,cost,rates,
                                          threshold,start=start,cmd=cmd,gap=gap)
                if rows:
                    res[key]=rows
    return dict(model='grant barrier; 264 MiB; both eligible; no fit',
                key='window_KiB-first_grow_KiB-bio_KiB-gap_per_MiB_KiB-rd1_MiB_s-jump_ms',
                columns=['end_ms','overlap_data_ms','changes','jumps','rd1_KiB','p99_grant_ms','seek_sum_ms','seek_during_peer_data_ms','neither_transfers_ms'],
                cases=res,history=history(n,h))


if __name__=='__main__':
    if not __debug__:
        raise SystemExit("use checks")
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(suite(Path(sys.argv[1]),tmp),sort_keys=True,indent=1))
