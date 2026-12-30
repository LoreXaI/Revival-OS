"""Replay trace and native N256. The guest is not an HDD timing model."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import math

BASE=['128:128:0','1024:128:0','1024:4096:0','128:4096:0','256:128:0','512:128:0']
REGION=['128:128:4096','1024:128:4096','8192:128:4096','8192:128:0']
ORDERS={'base':BASE,'reverse':BASE[::-1],'region':REGION,'control':REGION[::-1]}
M=2**20

def need(v, *args):
    if not v:
        raise ValueError(args)

def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def extract(folder):
    run=folder
    end=json.loads((run/'end.json').read_bytes())
    for name in ('console','start.json'):
        need(sha(run/name)==end[name],name)
    start=json.loads((run/'start.json').read_bytes())
    text=(run/'console').read_text()
    need('FINISH rc=0' in text and 'VERIFIED LDMIA-U ' in text and
         'System halted instead' in text and not re.search('BUG:|WARNING: CPU:|Kernel panic|Oops:',text),folder)
    keep=('PRE LIMIT PROFILE WINDOW DOSE CPU RPC MD B C IO MEM END-DOSE '
          'GAPS TRACE DISK DECISIONS COMPLETE READ: RA-RESTORED MEMBERS-RESTORED '
          'RESTORED LOCAL NEGATIVE-ABI NEGATIVE-SHA VERIFIED FINISH SELECT-ARMED '
          'SELECT-OFF COUNTER FAULT-EIO FAULT-CLEAN TAIL-PASS FUNCTIONAL-PASS').split()
    records=[' '.join(x.split()) for x in text.splitlines() if x.split() and x.split()[0] in keep]
    return dict(pins={**end,'end.json':sha(run/'end.json')},case=start['case'],
                kernel=start['boot']['kernel'],mode=start['mode'],kit=start['kit'],records=records)

def intervals(a, z):
    out={}
    for name in ('MD','B','C'):
        d=[y-x for x,y in zip(a[name],z[name])]
        need(min(d[:3])>=0, name)
        out[name]=dict(reads=d[0],merges=d[1],sectors=d[2],writes=d[4])
    ticks=sum(z['CPU'][i]-a['CPU'][i] for i in (0,1,2,5,6,7))
    out.update(ticks=ticks,reads_nfs=z['RPC'][7]-a['RPC'][7],
               bytes_nfs=z['IO'][0]-a['IO'][0])
    return out

def report(series, name):
    records=series['records']
    need('NEGATIVE-ABI' in records and 'NEGATIVE-SHA' in records and
         'RA-RESTORED 128' in records, name)
    local=name not in ORDERS
    if not local:
        need('MEMBERS-RESTORED 128 128' in records and 'RESTORED 32768' in records, name)
    last=0
    data=[]
    for s in records:
        tag,*v=s.split()
        if tag=='PROFILE':
            p=v[0]
            row={'setting':p}
            done=[]
            limits={}
            if local:
                win=row
        elif tag=='LIMIT' and 'limits' in locals():
            limits[v[0]]=list(map(int,v[1:]))
        elif tag=='WINDOW':
            win=row[v[0]]={}
            if v[0]=='stream':
                md,mem,_=map(int,p.split(':'))
                need(limits['md0'][0]==md and limits['sdb'][0]==limits['sdc'][0]==mem, p)
        elif tag=='DOSE':
            label=v[0]
            done.append(label)
            dose,ns,cpu=map(int,v[1:])
            need(dose==(264 if label=='stream' else 8)*M and ns>0,label)
            before,after={},{}
        elif tag in ('CPU','RPC','MD','B','C','IO','MEM'):
            edge=after if tag in before else before
            if tag in ('CPU','RPC','IO'): v=v[1:]
            if tag!='MEM':
                edge[tag]=list(map(int,v))
        elif tag=='GAPS':
            gaps=sorted(int(k) for k in v)
            need(sum(gaps)==ns and len(gaps)==(33 if label=='stream' else 8 if label=='peer1' else 128),label,len(gaps))
            times=dict(ns=ns,process_ns=cpu,unit_KiB=8192 if label=='stream' else 1024 if label=='peer1' else 64,
                       p50_p95_p99_max_ns=[gaps[math.ceil(q*len(gaps))-1] for q in (.50,.95,.99,1)])
            if label=='stream':
                delta=intervals(before,after)
                n=delta['B']['reads']+delta['C']['reads']
                b=delta['B']['sectors']
                c=delta['C']['sectors']
                need(n>0 and b+c>=264*2048 and delta['bytes_nfs']==dose, delta)
                win.update(delta,guest_busy_ms_MiB=round(delta['ticks']*10/264,4),
                    member_KiB=round((b+c)/(2*n),3),minor_pct=round(100*min(b,c)/(b+c),3),
                    member_reads=n)
            win[label]=times
        elif tag=='TRACE':
            calls,pages,ahead,found,winmax,fwin,cap,raw,err,busy,joint=map(int,v)
            need(err==0 and 0<=joint<=busy, p)
            win.update(ra_calls=calls,ra_pages=pages,lookahead_arg=ahead,
                       present=found,max_pages=winmax,fd_pages=fwin,io_pages=cap,raw_ra=raw,
                       busy_ns=busy,joint_ns=joint,both_pct=round(100*joint/busy,3) if busy else None)
        elif tag=='DISK':
            d,issued,completed,peak,sectors,first,end=map(int,v)
            need(issued==completed and first<=end, s)
            win[f'd{d}']=dict(issued=issued,peak=peak,sectors=sectors,first_ns=first,last_ns=end)
        elif tag=='READ:':
            need(v[0]==v[1] and v[2]=='0' and v[-1]=='0',s)
            row['mount_reads']=int(v[0])
        elif tag=='LOCAL':
            if v[0]=="seed": continue
            need(v[-1]=='OK' and int(v[1])==int(p.split(':')[3])*1024
                 and int(v[2])==int(p.split(':')[4])*M,s)
            done.append(v[0])
        elif tag=='DECISIONS':
            dec=int(v[0])-last
            last+=dec
            row['decisions']=dec
            region=int(p.split(':')[2])
            need(dec>=0 and (region or dec==0),p)
        elif tag=='COMPLETE':
            need(v==[p] and done==([p.split(':')[0]] if local else ['stream','peer1','peer2']),p,done)
            if name!='base':
                for w in ([row] if local else [row['stream'],row['pair']]):
                    need(w['raw_ra']==0 and 'd0' in w and 'd1' in w,p)
            data.append(row)
    if not local:
        need([r['setting'] for r in data]==ORDERS[name],name)
    return data


def reduce_all(boots):
    out={name:report(boots[name],name) for name in (*ORDERS,'local','train','order')}
    need([len(out[k]) for k in ('local','train','order')]==[14,12,8],'local')
    for key in ('local','train','order'):
        need('LOCAL seed 1048576 276824064 OK' in boots[key]['records'],key)
        for row in out[key]:
            mode,ra,sel,step,size=row['setting'].split(':')
            sectors=sum(row[d]['sectors'] for d in ('d0','d1'))
            need((int(sel)>0)==(row['decisions']>0),row['setting'])
            if int(size)==264:
                need(sectors>=264*2048 and row['fd_pages']==int(ra)//4,row['setting'],sectors)
            if mode=='hot':
                need(not sectors and row['ra_calls']==0,mode)
    for k in ('train','order'):
        seq=[z['setting'] for z in out[k]]
        if k=='train': seq=seq[:6]
        need(seq==seq[::-1],k)
    for name in ('region','control'):
        for r in out[name]:
            need((r['decisions']>0)==(r['setting'].split(':')[-1]!='0'),r['setting'])
    return out


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('--extract',type=Path)
    args=ap.parse_args()
    src=args.folder/'observations.json'
    dst=args.folder/'results.json'
    def save(f,d):
        with f.open('x') as out:
            json.dump(d,out,indent=2,sort_keys=True)
            out.write('\n')
    if args.extract:
        raw={n:extract(args.extract/'boots'/n/'run') for n in (*ORDERS,'local','train','order')}
        results=reduce_all(raw)
        save(src,raw)
        save(dst,results)
    need(reduce_all(json.loads(src.read_bytes()))==json.loads(dst.read_bytes()),'replay')
    print('PASS',sha(src),sha(dst))
