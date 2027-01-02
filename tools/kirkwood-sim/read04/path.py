# SPDX-License-Identifier: GPL-3.0-or-later
"""RAID1-READ-04. Separate observed intervals from conditional Linux geometry."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from diagv3.fronts.review import check, locate, reduce_arm


SIM = '43c79e936bd99b57562567f2199ead1624ae84f0'
CANDIDATE = '96f90f578ba6656a7325d6fca952c9f0d5a06242'
ORIGINAL = '57ddd1e936bdc7f8054deec28b848eaaf5d40a73'
FIXTURE = '6b7ffb755453a87fcba8f433d2cdf6e2d044fb03'
ROOT = Path(__file__).resolve().parents[3]
E = 'wiki/docs/testing/evidence/'
K = 1024
M = 1024*K
P = 4096
UNIT = 64*M


def windows(start=1024*M, useful=264*M, eof=5120*M):
    """Cold, 128 KiB aligned buffered reads, no prior history, full allocations."""
    check(start % (32*P) == useful % (32*P) == 0 and start+useful<=eof, 'request')
    # First 32 pages at a nonzero offset have no prior cache context.
    # The next sync window has async=16. Its marker opens the first 32/32.
    eligible = 64 if start else 32
    first = (eligible+4096)*P
    marks = [m for m in range(first, useful, 128*P) if start+m+160*P<=eof]
    return marks, [(m+32*P, m+160*P) for m in marks]


def prefix_required(ext4_pieces):
    """Minimum completed KiB before looking up marker at +384 KiB, aligned case."""
    check(sum(ext4_pieces)==512 and all(n>0 and n%4==0 for n in ext4_pieces),'grant')
    done=0
    for length in ext4_pieces:
        if done>=384:
            break
        done+=length
    return done


def child_bios(x, length):
    """Sector-aligned byte addresses, both HDDs entirely eligible."""
    end = x+length
    while x<end:
        nxt = min(end, (x//UNIT+1)*UNIT)
        yield x, nxt-x
        x = nxt


def choose(x, nxt, head, pending):
    # Only for the healthy two-HDD path, raid1.c:767-842. Ties take first.
    for i in range(2):
        if x in (nxt[i],head[i]):
            return i, bool(i)  # second readable candidate sets R1BIO_FailFast
    if not min(pending):
        return pending.index(0), True
    return min(range(2),key=lambda d:abs(head[d]-x)), True


def native(x, nxt, head, pending):
    return choose(x,nxt,head,pending)[0]


def replay_layout(split=None, phase=0):
    """Separate (ext4 parent) vs chained (MD child) completion. No disk timings."""
    marks, grants = windows()
    spans = [(x,x+32*P) for x in range(0,grants[0][0],32*P)] + grants
    # Synthetic discontinuity inserts a hole in the LBA map, not in the file.
    counts = [0,0]
    switches = children = independent = parents = 0
    prev = None
    nxt, head = [0,0], [0,0]
    for lo,hi in spans:
        ready = [lo,hi]
        if split and lo<split<hi:
            ready.insert(1,split)
        pending = [0,0]
        for a,b in zip(ready,ready[1:]):
            parents += 1
            base = 1024*M+phase+a+(4*M if split and a>=split else 0)
            for x,length in child_bios(base,b-a):
                children += 1
                d = native(x,nxt,head,pending)
                switches += prev is not None and d!=prev
                prev = d
                nxt[d] = x+length
                counts[d] += length//K
                pending[d]+=1
        independent += int(all(pending))
        # One controlled assumption: prior grant drained before next one.
        head = nxt.copy()
    return dict(ext4=parents, md=children, by_disk_KiB=counts,
                switches=switches, grants_both_pending=independent)


def depth(events,ext,enter,growth):
    active = {}
    peak = peak_n = peak_gap = 0
    sizes = Counter()
    groups = {}
    ready = {}
    prefix = 0
    for t,k,x,n,d,*_ in events:
        if k not in (enter,enter+1):
            continue
        off,_ = locate(ext,x,n)
        check(off is not None,'foreign')
        key = (x,n,d)
        if k==enter:
            check(key not in active and off>=prefix,'repeated')
            active[key]=off
            peak = max(peak,sum(y[1] for y in active))
            peak_n = max(peak_n,len(active))
            sizes[n]+=1
            peak_gap = max(peak_gap,off+n-prefix)
        else:
            check(active.pop(key)==off and off not in ready,'completion')
            ready[off]=n
            while prefix in ready:
                prefix+=ready.pop(prefix)
        if growth:
            # Historical V3 stream uses 256 pages per grant, not GROW512.
            rel = off-(growth[1]+32)*8
            if rel>=0:
                g,rem=divmod(rel,2048)
                check(rem+n<=2048,'command spans windows')
                state=groups.setdefault(g,[t,t,0])
                state[1]=t
                if k==enter:
                    state[2]+=n
    check(not active and not ready and prefix>=65536,'drain')
    out = dict(depth=peak_n, peak_pending_sectors=peak, peak_end_minus_prefix_sectors=peak_gap,
               sizes_sectors={str(k):v for k,v in sorted(sizes.items())})
    if growth:
        check(sorted(groups)==list(range(growth[0])) and all(v[2]==2048 for v in groups.values()),'coverage')
        dt = [groups[i+1][0]-groups[i][1] for i in range(len(groups)-1)]
        out.update(adjacent_overlaps=sum(g<0 for g in dt), min_gap_ns=min(dt))
    return out


def observed(order,r):
    a=reduce_arm(r,order['ext'])
    check(a['clean'] and not a['after_choice_mismatch'] and not a['outside_sectors'],'selector')
    dec=[e for e in r['events'] if e[1]==1]
    check(all(native(e[2],e[7:9],e[9:11],e[11:13])==e[4] for e in dec),'decision')
    def item(layer,enter):
        b=a[layer]
        return dict(**depth(r['events'],order['ext'],enter,r['growth']),
                    counts=b['by_member'],both_ns=b['useful_both_ns'],union_ns=b['useful_union_ns'])
    return dict(extents=len(order['ext']), switches=a['switches'], reasons=a['reasons'],
                first_change=a['first'], MD=item('md_bio',2), SCSI=item('scsi',4))


def faults(v,b):
    rows = {}
    for key,r in v['runs'].items():
        check(r['read_eio'] and r['ext4_reassembled_ro'] and not r['final_degraded']
              and not r['mismatch_cnt'],'fault receipt')
        if r['probes']:
            p = r['probes']
            check(p[0][2] in (0,1) and p[1][1:3]==[1,-1] and p[-1][0]==0,'retry')
        rows[key]=[r['read_eio'],r['write_eio'],r['probes'][0][2] if r['probes'] else None]
    for key in ('1.latent','1.reassembled','2.reboot-ro','2.reboot-rw'):
        s=b['states'][key]
        check(s['status']=='[UU]' and s['md']['degraded']=='0','residual')
        start=32768
        for sector,length in s['devices']['sdd']['bad_blocks']:
            check(sector==start,'bad block gap')
            start+=length
        check(start==34688,'bad end')
    return dict(read_eio_write_eio_rr=rows, residual_sectors=b['retained_interval_half_open'])


def report():
    pins = {}
    def get(rev, path):
        data = subprocess.check_output(['git','show',rev+':'+path],cwd=ROOT)
        pins.setdefault(rev,{})[path]=hashlib.sha256(data).hexdigest()
        return data
    def trace(name):
        return json.loads(get(SIM,E+'diag-v3/v2/'+name+'.json'))
    data = trace('sequence')
    replay = {}
    for label in ('direct','reverse','frag'):
        order=data[label]
        for r in order['runs']:
            if r['region']==0 and r['policy']==0:
                mode = 'GROW1024' if r['mode']=='stream' else 'MD'+str(r['md'])
                replay[label+'-'+mode]=observed(order,r)
    for i,order in enumerate(trace('events')['orders']):
        for r in order['runs']:
            if r['region']==0 and r['md']==128 and r['mode']=='single':
                replay[f'control{i}-MD128']=observed(order,r)
    check(len(replay)==11,'guest')
    get(SIM,'tools/kirkwood-sim/diagv3/fronts/review.py')
    path=E+'raid1-read-03/physical-v1/local.json'
    physical=get(ORIGINAL,path)
    check(physical==get(CANDIDATE,path),'03 changed')
    marks, grants=windows()
    grow=[]
    for lot in json.loads(physical):
        for r in lot['rows']:
            if r['mode']!=3:
                continue
            check([r['first_B'],r['last_B'],r['grants'],r['maxgap_pages']]==
                  [marks[0],marks[-1],len(marks),128],'grant geometry')
            check(not any(r['members']['rd1']) and r['members']['rd0'][2]*512==grants[-1][1],'sectors')
            grow.append(dict(lot=lot['lot'],rd0=r['members']['rd0'][:3],irq=r['sata7042']))
    check(len(grow)==2,'GROW')
    get(CANDIDATE,'kernel/grow512-191/grow512.patch')
    get(CANDIDATE,'buildroot/board/ts419/patches/linux/0010-raid1-check-ldmia.patch')
    get(FIXTURE,'tools/raid1-read-03/probe.c')
    arm=json.loads(get(CANDIDATE,E+'grow512-191/arm-v1/guest.json'))
    trial={g:{x['case'].split()[0]:[x['reads'],x['sectors512']] for x in arm[g]['doses']
             if ' 270336 128' in x['case']} for g in ('ref','trial')}
    return dict(source_sha256=pins, measured_03=grow, observed_guest=replay,
                virtio=faults(trace('virtio'),trace('residual')), ordinary_guest=trial,
                cold_KiB=dict(offset=1024*K,first_marker=marks[0]//K,
                              first_start=grants[0][0]//K,last_marker=marks[-1]//K,
                              end=grants[-1][1]//K,step=512,tail=128,count=len(marks)),
                prefix_KiB={str(n):prefix_required([n]*(512//n)) for n in (128,256,512)},
                conditional=dict(aligned=replay_layout(),shifted_128KiB=replay_layout(phase=128*K),
                                 break_before_tail=replay_layout(grants[0][0]+384*K)))


if __name__=='__main__':
    dst=Path(sys.argv[1])
    raw=json.dumps(report(),indent=2,sort_keys=True)+'\n'
    if dst.exists():
        check(dst.read_text()==raw,'different result')
    else:
        dst.write_text(raw)
    print(hashlib.sha256(raw.encode()).hexdigest())
