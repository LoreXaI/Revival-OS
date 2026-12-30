"""Reproduce the numeric report from anonymous guest rows, without a guest."""
import argparse
import json
import math
from pathlib import Path
from raid1read.reduce import intervals, sha, need, M

EARLY='3be2bf66af1ceb4cbcf2d3df94aeeb775c817fa98a8d93a3d6630f746f5d8210'
FINAL='7ef00b8e68bb272ad38e8ccae7d73990292eff6cd6c0a634bbcf777c9a5d157a'
NFS=['128:128:0:1','512:128:0:1','1024:128:0:1','128:128:0:512',
     '128:128:0:1024','128:128:0:8192','128:128:4096:8192']
KEEP=set(('PROFILE COMPLETE LIMIT WINDOW CPU RPC MD B C IO MEM GAPS TRACE DISK '
          'GROW DECISIONS DOSE READ: CACHE TIMING STEPS RESIDENT PHASE CHANGE '
          'PID LOCAL VERIFIED FINISH NEGATIVE-ABI NEGATIVE-SHA RESTORED '
          'MEMBERS-RESTORED RA-RESTORED').split())


def receipt(path):
    pins=json.loads((path/'end.json').read_bytes())
    need(pins=={k:sha(path/k) for k in ('console','start.json')},path)
    start=json.loads((path/'start.json').read_bytes())
    log=(path/'console').read_text()
    need('System halted instead' in log and
         all(s not in log for s in ('Oops:', 'Kernel panic','WARNING: CPU:', 'BUG:')),path)
    text=[' '.join(l.split()) for l in log.splitlines() if l.split() and l.split()[0] in KEEP]
    return dict(pins={**pins,'end.json':sha(path/'end.json')},kernel=start['boot']['kernel'],
                boot=start['boot'],kit=start['kit'],rows=text)


def clock(ns,cpu,steps,dose,unit):
    need(sum(steps)==ns and min(steps)>0 and len(steps)==math.ceil(dose/unit),dose)
    steps=sorted(steps)
    return dict(bytes=dose,unit=unit,ns=ns,cpu_ns=cpu,
                guest_MiB_s=round(dose*1e9/M/ns,3),
                process_ms_MiB=round(cpu*M/1e6/dose,4),
                p50_p95_p99_max_ns=[steps[math.ceil(q*len(steps))-1] for q in (.5,.95,.99,1)])


def one(seq):
    need(len(seq)==1,seq[:2])
    return seq[0]


def fields(block,tag):
    return [s.split()[1:] for s in block if s.split()[0]==tag]


def nums(block,tag):
    return [list(map(int,l)) for l in fields(block,tag)]


def trace(block,i=0):
    cap,attempts,grants,first,scans=nums(block,'GROW')[i]
    calls,pages,ahead,found,win,fd,io,raw,err,busy,joint=nums(block,'TRACE')[i]
    need(not err and not raw and 0<=joint<=busy and grants<=attempts,block[:1])
    need(cap>=10000 or not grants or first>=4096,first)
    ds=nums(block,'DISK')[2*i:2*i+2]
    need([x[0] for x in ds]==[0,1] and all(x[1]==x[2] and x[5]<=x[6] for x in ds),ds)
    return dict(cap_KiB=cap,callbacks=attempts,grants=grants,first_index=first,
                scans=scans,calls=calls,pages=pages,lookahead_arg=ahead,present=found,
                max_pages=win,fd_pages=fd,io_pages=io,busy_ns=busy,joint_ns=joint,
                both_pct=round(100*joint/busy,3) if busy else None,
                sectors=sum(x[4] for x in ds),bios=sum(x[1] for x in ds))


def nfs(block):
    md,member,region,cap=map(int,block[0].split()[1].split(':'))
    q={n:list(map(int,v)) for n,*v in fields(block,'LIMIT')}
    need(q['md0'][0]==md and q['sdb'][0]==q['sdc'][0]==member==128, q)
    need(fields(block,'WINDOW')==[['stream'],['pair']],block[0])
    result={}
    labels=[]
    for (label,b,t,c),g in zip(fields(block,'DOSE'),nums(block,'GAPS'),strict=True):
        labels.append(label)
        need(int(b)==(264 if label=='stream' else 8)*M,label)
        result[label]=clock(int(t),int(c),g,int(b),dict(stream=8*M,peer1=M,peer2=M//16)[label])
    need(labels==['stream','peer1','peer2'],labels)
    edges=[{},{}]
    for tag in ('MD','B','C','CPU','RPC','IO'):
        for edge,v in zip(edges,fields(block,tag)[:2],strict=True):
            edge[tag]=list(map(int,v[1:] if tag in ('CPU','RPC','IO') else v))
    delta=intervals(*edges)
    reads=delta['B']['reads']+delta['C']['reads']
    sectors=delta['B']['sectors']+delta['C']['sectors']
    need(reads>0 and sectors>=264*2048 and delta['bytes_nfs']==264*M,delta)
    mount=one(nums(block,'READ:'))
    need(mount[0]==mount[1] and mount[2]==mount[-1]==0,mount)
    def cache(key):
        a,b=[int(x.split()[-1]) for x in block if x.startswith('CACHE '+key+':')]
        return b-a
    result.update(delta,reads=reads,mean_KiB=round(sectors/2/reads,2),sectors=sectors,
                  guest_busy_ms_MiB=round(delta['ticks']*10/264,4),
                  trace=trace(block),pair=trace(block,1),mount_reads=mount[0],
                  hits=cache('cache hits'),acquisitions=cache('acquisitions'),
                  allocations=cache('allocations'),decisions=one(nums(block,'DECISIONS'))[0])
    need(result['trace']['cap_KiB']==(0 if cap==1 else cap),cap)
    return result


def local(block):
    mode,md,cap,kib=block[0].split()[1].split(':')
    dose,t,c,hints=one(nums(block,'TIMING'))
    need(int(kib)*1024==dose and one(fields(block,'LOCAL'))==[mode,'65536',str(dose),'OK'],mode)
    before,after=nums(block,'RESIDENT')
    r=trace(block)
    need(r['cap_KiB']== (0 if int(cap)==1 else int(cap)),cap)
    if mode in ('plain','late','seq') and dose>=16*M:
        need(before[1]==0 and r['sectors']>=dose//512,block[0])
    if mode=='warm':
        need(not r['sectors'] and not r['calls'],mode)
    return {**r,**clock(t,c,one(nums(block,'STEPS')),dose,M), 'events':hints,
            'first_ns':one(nums(block,'STEPS'))[0], 'resident_before':before,
            'resident_after':after,'extra_KiB':(r['sectors']-dose//512)/2}


def decode(name,raw):
    lines=raw['rows']
    need(raw['kernel']==('6d3d38ce773ddf5514e09b9caa4f06c504ccfa9d8354d2d1116c7d688feb21de' if name=='restricted' else '610520d7a5d23ee167a87273057a889568ed3c47dae2e39a4860b7b9596559a2' if name=='volume' else EARLY if name in ('pilot','initial','hints') else FINAL),name)
    need(raw['kit']['raid1.ko']=='365dd5218f7660f6fc6a91b6eff26de3e1ce8d337fd89bd0c55bb06ff83d5d92',name)
    for s in ('NEGATIVE-ABI','NEGATIVE-SHA','RA-RESTORED 128','FINISH rc=0',
              'VERIFIED LDMIA-U services raid1 2 1.0','LOCAL seed 1048576 276824064 OK'):
        need(lines.count(s)==1,s)
    is_nfs=name in ('pilot','up','down')
    if is_nfs:
        need('MEMBERS-RESTORED 128 128' in lines and 'RESTORED 32768' in lines,name)
    a=[i for i,l in enumerate(lines) if l.startswith('PROFILE ')]
    b=[i for i,l in enumerate(lines) if l.startswith('COMPLETE ')]
    out={}
    counter=0
    for i,j in zip(a,b,strict=True):
        key=lines[i].split()[1]
        need(i<j and lines[j]=='COMPLETE '+key and key not in out,key)
        block=lines[i:j]
        if is_nfs:
            item=out[key]=nfs(block)
            item['decisions']-=counter
            counter+=item['decisions']
            need(item['decisions']>=0 and (item['decisions']>0)==(key.split(':')[2]!='0'),key)
        elif name in ('volume','restricted'):
            dynamic=key in ('low','bound','live','disabled','eio')
            count=6 if dynamic else 3
            need(nums(block,'PHASE')==[[k] for k in range(count)],key)
            for tag,n in [('TRACE',count),('GROW',count),('DISK',2*count),
                          ('RESIDENT',0 if key.startswith('nfs') else count)]:
                need(len(nums(block,tag))==n,(key,tag))
            w=[trace(block,k) for k in range(count)]
            if dynamic:
                codes=[30002]*6 if key=='live' else [30001]*6
                if name=='restricted':
                    codes=[10128,11024,30001,11024,20000,11024]
                if key=='eio':
                    codes[2:4]=[30003,30003]
                need([z['cap_KiB'] for z in w]==codes,key)
            need(dynamic or [z['cap_KiB'] for z in w]==([20000,11024,20000] if key=='pause' else [10128,11024,10128 if key in ('loose','nfs10128') else 20128]),key)
            out[key]=dict(windows=w,resident=nums(block,'RESIDENT'),cache=fields(block,'CACHE'))
            if key.startswith('nfs'):
                need(one(fields(block,'DOSE'))[:2]==['stream',str(264*M)],key)
                need('RESTORED 32768' in lines and 'MEMBERS-RESTORED 128 128' in lines,key)
                mount=one(nums(block,'READ:'))
                need(mount[0]==mount[1] and mount[2]==mount[-1]==0,key)
                out[key]['reads']=mount[0]
        elif name=='live':
            if key=='pid':
                need('PID PASS EBADF REUSE' in block and nums(block,'PHASE')==[[k] for k in range(6)],key)
                out[key]=dict(change=one(nums(block,'CHANGE')),windows=[trace(block,k) for k in range(6)])
            else:
                out[key]=dict(before=trace(block),after=trace(block,1),resident=nums(block,'RESIDENT'))
        else:
            out[key]=local(block)
    if is_nfs:
        need(list(out)==(NFS[::-1] if name=='down' else NFS),name)
    if name in ('volume','restricted'):
        order=('bound low live disabled eio loose trim pause large explicit random noreuse nfs10128 nfs20128'
               if name=='volume' else 'bound eio trim pause large explicit random noreuse nfs20128')
        need(list(out)==order.split(),name)
    return out


def replay(raw):
    out={n:decode(n,v) for n,v in raw.items()}
    for n in ('up','down'):
        d=out[n]
        r=d[NFS[0]]['reads']
        den=r-min(d[k]['reads'] for k in NFS[1:3])
        need(den>0,'native')
        for k in NFS:
            d[k]['reduction_share_pct']=round(100*(r-d[k]['reads'])/den,3)
    return out

RUNS=dict(pilot='up2',initial='forward',hints='hints',up='a',down='b',live='pid2',
          direct='c',reverse='d',controls='e',volume='vol2',restricted='restricted')


def extract(root):
    data={name:receipt(root/key/'run') for name,key in RUNS.items()}
    dst={}
    for key in ('up','native','inverse','live','pid'):
        path=root/key/'run'
        need(not (path/'end.json').exists(),key)
        dst[key]=dict(reason='fixture overwrote shell label services with cut' if key=='pid' else 'setup field rejected before first profile' if key=='up'
                      else 'host STOP, ASYM-01',pins={k:sha(path/k) for k in ('console','start.json')},
                      completed=(path/'console').read_text().count('COMPLETE '))
    dst['vol']=dict(reason='pre-boot compiler sign-compare rejection',pins={'log':sha(root/'vol/log')})
    return dict(observed=data,excluded=dst)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('--extract',type=Path)
    args=ap.parse_args()
    src=args.folder/'guest.json'
    dst=args.folder/'report.json'
    def save(f,d):
        with f.open('x') as out:
            json.dump(d,out,indent=2,sort_keys=True)
            out.write('\n')
    if args.extract:
        raw=extract(args.extract)
        results=replay(raw['observed'])
        save(src,raw)
        save(dst,results)
    raw=json.loads(src.read_bytes())
    need(set(raw['observed'])==set(RUNS),'cases')
    need(replay(raw['observed'])==json.loads(dst.read_bytes()),'replay')
    print('PASS',sha(src),sha(dst))
