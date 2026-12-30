"""Replay both layers from ordered, address-free events. No disk model fitting."""
from pathlib import Path
import hashlib
import json
import re
import struct
import sys
from collections import Counter

FMT=struct.Struct('<Q12I')
KINDS=['decision','md_submit','md_done','scsi_issue','scsi_done','rejected']
WHY=['none','sequential','idle','closest','RR']
USE=65536

def check(ok,where):
    if not ok:
        raise ValueError(where)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def extract(folder):
    console=(folder/'console').read_text()
    check('PASS-MATRIX\n' in console and not re.search(
        r'(?im)^(?:Oops|WARNING:|BUG:|I/O error|Kernel panic|FAIL line)',console),'console')
    ext=[list(map(int,p)) for p in re.findall(r'(?m)^EXT (\d+) (\d+) (\d+) (\d+)',console)]
    end=0
    for log,phy,length,flags in ext:
        check(log==end and length and flags in (0,1),'extent')
        end+=length
    check(end==81920 and ext[-1][-1]==1,'map')
    runs=[]
    for part in re.split(r'(?m)^MATRIX ',console)[1:]:
        md,region,mode,index=part.splitlines()[0].split()
        path=folder/(index+'.bin')
        stats={}
        for tag,d,raw in re.findall(r'(?m)^(PRE|POST) sd([bc]) +([\d ]+)$',part):
            stats[tag+d]=list(map(int,raw.split()))
        endpoints=[[stats['POST'+i][k]-stats['PRE'+i][k] for k in (0,2)] for i in 'bc']
        used,ahead,start,finish=map(int,re.search(
            r'(?m)^DATA32 '+mode+r' (\d+) (\d+) (\d+) (\d+) OK$',part).groups())
        hits=re.findall(r'(?m)^RA mode=1 hits=\d+ grant=(\d+) first=(\d+)',part)
        events=[]
        for row in FMT.iter_unpack(path.read_bytes()):
            events.append([row[0]-start,*row[1:13 if row[1]==1 else 7]])
        params=re.findall(r'(?m)^ORDER (\d+)$',part)
        aux={}
        if params:
            ticks,cpu,n=map(int,re.search(r'(?m)^COST (\d+) (\d+) (\d+)$',part).groups())
            lat=[int(v) for line in re.findall(r'(?m)^LAT ([\d ]+)$',part) for v in line.split()]
            check(len(lat)==n,'lat')
            aux=dict(policy=int(params[0]),ticks=ticks,cpu_ns=cpu,read_us=lat)
        runs.append(dict(**aux,writes=[stats['POST'+i][6]-stats['PRE'+i][6] for i in 'bc'],
                         id=int(index),md=int(md),region=int(region),mode=mode,
                         consumed_resident=used,future=ahead,duration_ns=finish-start,
                         growth=list(map(int,hits[0])) if hits else None,
                         counts=endpoints,pin=sha(path),events=events))
    pins=dict(re.findall(r'(?m)^([a-zA-Z0-9._-]+) ([a-f0-9]{64})$',(folder/'host.log').read_text()))
    check(set(pins)=={'launcher','rootfs.ext4','versatile-pb.dtb','qemu-system-arm',
                      'arm-linux-gcc','zImage','fixture'},'host tools')
    return dict(ext=ext,console=sha(folder/'console'),host=sha(folder/'host.log'),pins=pins,runs=runs)

def locate(ext,lba,n):
    for i,(log,phy,length,flags) in enumerate(ext):
        if phy<=lba and lba+n<=phy+length:
            return log+lba-phy,i
    return None,None

def measure(events,ext,enter,leave,size=USE):
    active={}
    pending=[0,0]
    useful=[0,0]
    started=0
    both=union=productive=use=0
    cursor=None
    phase=[[0,0,0,0] for i in range(4)]
    totals=[[0,0],[0,0]]
    coverage=[]
    q=0
    for t,k,x,n,d,why,flags,*_ in events:
        if k not in (enter,leave):
            continue
        check(not why and n>0 and d in (0,1),'I/O status')
        if cursor is None:
            cursor=t
        dt=t-cursor
        cursor=t
        if any(pending):
            union+=dt
        if all(pending):
            both+=dt
        if any(useful):
            use+=dt
            phase[q][2]+=dt
        if all(useful):
            productive+=dt
            phase[q][3]+=dt
        key=(d,x,n)
        offset,_=locate(ext,x,n)
        if k==enter:
            check(key not in active,'duplicate')
            good=0 if offset is None else min(n,max(0,size-offset))
            active[key]=good
            if good:
                coverage.append([offset,offset+good])
                useful[d]+=1
                q=min(3,started//16384)
                phase[q][d]+=good
                started+=good
            pending[d]+=1
            totals[d][0]+=1
            totals[d][1]+=n
        else:
            check(key in active,'unmatched')
            if active.pop(key):
                useful[d]-=1
            pending[d]-=1
    check(not active and started==size,'incomplete')
    limit=0
    for x,end in sorted(coverage):
        check(x==limit and end>x,'hole or duplicate data')
        limit=end
    check(limit==size,'data')
    return dict(both_ns=both,union_ns=union,useful_both_ns=productive,
                useful_union_ns=use,by_member=totals,phase=phase)

def reduce_arm(run,ext,size=USE):
    events=run['events']
    check(0<len(events)<4096 and all(a[0]<=b[0] for a,b in zip(events,events[1:])),'clock or overflow')
    check(all(0<e[1]<6 for e in events),'event')
    md=measure(events,ext,2,3,size)
    scsi=measure(events,ext,4,5,size)
    check(scsi['by_member']==run['counts'],'diskstats')
    dec=[e for e in events if e[1]==1]
    check(Counter(tuple(e[2:5]) for e in dec)==Counter(tuple(e[2:5]) for e in events if e[1]==2),'decisions')
    check([x[1] for x in scsi['by_member']]==[x[1] for x in md['by_member']],'MD sectors')
    check((run['mode']=='stream')==bool(run['growth']) and
          (not run['growth'] or (run['growth'][0] and run['growth'][1]>=4096)),'growth')
    last=None
    changes=[]
    reasons=Counter()
    stale=0
    for i,e in enumerate(dec):
        t,k,x,n,d,why,flags,*state=e
        nxt,head,p=state[:2],state[2:4],state[4:]
        matches=[j for j in (0,1) if x in (nxt[j],head[j])]
        if run['region']:
            expect=(4,(x//(run['region']*2))&1)
            check((why,d)==expect,'region')
        elif matches:
            expect=(1,matches[0])
        elif not min(p):
            expect=(2,p.index(0))
        else:
            expect=(3,min(range(2),key=lambda j:abs(x-head[j])))
        stale+=int(expect!=(why,d))
        reasons[WHY[why]]+=1
        if last and d!=last[4]:
            off,idx=locate(ext,x,n)
            prev,prev_idx=locate(ext,last[2],last[3])
            changes.append(dict(i=i,lba=x,n=n,to=d,why=WHY[why],pending=p,next=nxt,
                                head=head,delta=x-last[2]-last[3],extent=[prev_idx,idx],
                                logical=[prev,off],flags=flags))
        last=e
    check(dec and dec[0][7:9]==[808,9000]
          and dec[0][-2:]==[0,0],'priming')
    clean=dec[0][9:11]==[808,9000] and not any(run['writes'])
    outside=sum(e[3] for e in dec if locate(ext,e[2],e[3])[0] is None)
    check(sum(v[1] for v in run['counts'])==size+outside+8*run['future'] and
          run['consumed_resident']*8==size,'residence')
    return {**{k:v for k,v in run.items() if k not in ('events','pin','read_us')},
            'outside_sectors':outside,'clean':clean,'head0':dec[0][9:11],
            'reasons':dict(reasons),'switches':len(changes),'first':changes[0] if changes else None,
            'meta':sum(bool(e[6]&1) for e in dec),'after_choice_mismatch':stale,
            'md_bio':md,'scsi':scsi}

def reduce_all(paths):
    rows=[]
    check(paths['orders'][0]['ext']==paths['orders'][1]['ext'],'same extents')
    for order,data in enumerate(paths['orders']):
        check(data['pins']['zImage']==paths['build']['kernel'],'image')
        ids=[r['id'] for r in data['runs']]
        check(ids==list(range(16))[::1-2*order],'order')
        for r in data['runs']:
            from interguest import NATIVE
            a=reduce_arm(r,data['ext'])
            check(NATIVE[r['id']]==(a['md'],a['region'],a['mode'],a['policy']),'arm')
            check(a['clean'] and not a['outside_sectors'] and a['after_choice_mismatch']==0,'state')
            check(len(r['read_us'])==512 and r['duration_ns']>0,'duration')
            if a['id']==4:
                a['path']=[e for e in r['events'] if e[1]==1 and e[5]!=1]
            rows.append(dict(order=order,**a))
    check(len(rows)==32,'arms')
    return dict(units='MD sectors 512 B, time ns, size KiB, pages 4096 B',
                scope='ARM926 UP, cold file, two independent orders, synthetic rotating flags',
                fit=False,rows=rows)

def dump(o):
    return json.dumps(o,indent=2,sort_keys=True)+'\n'

def main():
    out=Path(sys.argv[1])
    log=out/'events.json'
    result=out/'fronts.json'
    if len(sys.argv)==5:
        data=dict(build=json.loads(Path(sys.argv[2]).read_text()),orders=[extract(Path(a)) for a in sys.argv[3:]])
        report=reduce_all(data)
        log.write_text(json.dumps(data,separators=(',',':'),sort_keys=True)+'\n')
        result.write_text(dump(report))
    else:
        check(dump(reduce_all(json.loads(log.read_text())))==result.read_text(),'digest')
if __name__=='__main__':
    main()
