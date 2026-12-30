"""Numerical extract and checks. No sockets or subprocesses."""
from pathlib import Path
import math, json, hashlib, re, sys

HERE = Path(__file__).resolve().parent
PROFILES = ['64','256','512','256ra','512ra','locked']
OCTETS = 2**23

def need(ok, what):
    if not ok:
        raise ValueError(what)

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def extract(folder):
    receipt = json.loads((folder/'end.json').read_text())
    need(receipt == {k:digest(folder/k) for k in ('console','start.json')}, 'receipt')
    meta = json.loads((folder/'start.json').read_text())
    need(meta['case'] == ['raid1',2,'1.0'] and meta['tag'] == 'LDMIA-U', 'profile')
    lines = []
    for line in (folder/'console').read_text().splitlines():
        s = line.strip()
        if re.fullmatch(r'(?:RA|TEST|START|RUN|GAPS|RPC proc3|proc3|IO io|MD|B|C|CPU cpu|MEM MemAvailable:|READ:|WRITE:|COMMIT:|FSINFO:|bytes:|RESTORED|RA-RESTORED|WRITE-OK) [a-zA-Z0-9. ]+', s.replace('\t',' ')):
            lines.append(' '.join(s.split()))
        elif s in ('VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0','END-RUN'):
            lines.append(s)
        elif ' /tmp/nfs-read nfs ' in s:
            fields=s.split()[3].split(',')
            need('vers=3' in fields and 'proto=tcp' in fields,'NFSv3 TCP')
            lines.append('MOUNT '+' '.join(str(int(next(x.split('=')[1] for x in fields if x.startswith(k+'=')))) for k in ('rsize','wsize')))
    return dict(pins=receipt,receipt=digest(folder/'end.json'),kernel=meta['boot']['kernel'],
                kit={k:meta['kit'][k] for k in ('payload','probe','raid1.ko','services.sh')},records=lines)

def rows(lines,k):
    return [[int(x) for x in s[len(k)+1:].split()] for s in lines if s.startswith(k+' ')]

def delta(lines,k):
    a,b=rows(lines,k)
    return [v-u for u,v in zip(a,b,strict=True)]

def dose(lines,label):
    i=next(i for i,s in enumerate(lines) if s.startswith('RUN '+label+' '))
    block=lines[i:lines.index('END-RUN',i)]
    n,t,u,end,client=rows(block,'RUN '+label)[0]
    gaps=rows(block,'GAPS')[0]
    need(n==OCTETS-{'WX':4108,'RX':4095}.get(label,0) and sum(gaps)==u-t and
         len(gaps)==128 and t<u<=end and min(gaps)>0, 'dose')
    r = dict(label=label,bytes=n,start_ns=t,stop_ns=end,ms=(end-t)/1e6,
             fsync_ms=(end-u)/1e6 if label[0]=='W' else None,MiB_s=n*1e9/2**20/(end-t),
             client_ms_MiB=client*2**20/1e6/n,
             p50_p95_p99_max_ms=[sorted(gaps)[math.ceil(p*128/100)-1]/1e6 for p in (50,95,99,100)])
    if label in ('WX','RH','RX'):
        cpu=delta(block,'CPU cpu')
        rpc=delta(block,'RPC proc3')
        m=delta(block,'MD')
        bc=[delta(block,k) for k in ('B','C')]
        io=delta(block,'IO io')
        need(io==([0,OCTETS-13] if label=='WX' else [OCTETS,0]),'server io')
        r.update(busy_ms_MiB=(sum(cpu[:8])-sum(cpu[3:5]))*10*2**20/n,
                 rpc=[rpc[7],rpc[8],rpc[22]],md_r=m[0],md_sectors=m[2],
                 members_r=sum(x[0] for x in bc),members_merge=sum(x[1] for x in bc),
                 members_sectors=sum(x[2] for x in bc),
                 mem_available_kib=[int(s.split()[2]) for s in block if s.startswith('MEM ')])
    return r

def replay(data,order):
    lines=data['records']
    need(lines[:1]==['START 0 0'] and lines[-4:]==['RA-RESTORED 128','RESTORED 32768',
         'VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0'],'restore')
    idx=[i for i,s in enumerate(lines) if s.startswith('RA ')]+[len(lines)-4]
    expected=PROFILES if order=='fw' else PROFILES[::-1]
    result=[]
    need(len(idx)==13, 'matrix')
    for j,(a,b) in enumerate(zip(idx,idx[1:])):
        block=lines[a:b]
        _,arm,mode,limit=block[1].split()
        need(arm==expected[j%6] and mode==('ro' if j<6 else 'rw'),'order')
        size=512 if arm=='locked' else int(arm.removesuffix('ra'))
        ra=256 if arm.endswith('ra') else 128
        need(block[0]=='RA '+str(ra) and int(limit)==size*1024,'limits')
        negotiated=(64 if arm=='locked' else size)*1024
        need(rows(block,'MOUNT')==[[negotiated]*2], 'negotiation')
        runs={k:dose(block,k) for k in (('RX','RH') if mode=='ro' else ('WX','RD','WR'))}
        rpc=[rows(block,k+':')[-1] for k in ('READ','WRITE','COMMIT')]
        need(all(c[0]==c[1] and c[2]==0 and c[-1]==0 for c in rpc),'RPC errors')
        record=dict(profile=arm,mode=mode,ra=ra,negotiated_B=negotiated,runs=runs)
        if mode=='rw':
            need(block[-1]=='WRITE-OK '+arm, 'server cmp')
            pair=delta(block,'proc3')
            same=[pair[7],pair[8],pair[22]]
            need([x+y for x,y in zip(same,runs['WX']['rpc'])]==[x[0] for x in rpc],'RW reconcile')
            one,two=runs['RD'],runs['WR']
            start,end=min(one['start_ns'],two['start_ns']),max(one['stop_ns'],two['stop_ns'])
            common=min(one['stop_ns'],two['stop_ns'])-max(one['start_ns'],two['start_ns'])
            record.update(pair_rpc=same,both_ms=(end-start)/1e6,overlap_ms=common/1e6)
        else:
            need([x+y for x,y in zip(runs['RX']['rpc'],runs['RH']['rpc'])]==[x[0] for x in rpc],'RO reconcile')
        result.append(record)
    return result

def render(raw):
    return json.dumps(raw,sort_keys=True,indent=2)+'\n'

if __name__=='__main__':
    samples=HERE/'records.json'
    if len(sys.argv)==3 and sys.argv[1]=='extract':
        records={key:extract(Path(sys.argv[2])/key) for key in ('fw','rv')}
        samples.write_text(render(records))
    elif len(sys.argv)!=1:
        raise SystemExit('replay.py [extract PRIVATE_DIR]')
    records=json.loads(samples.read_text())
    result={k:replay(records[k],k) for k in ('fw','rv')}
    print(render(result),end='')
