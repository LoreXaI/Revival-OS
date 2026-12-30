"""Public extraction from the private ARM926 proof for the temporary NFS export."""
from pathlib import Path
import sys
import hashlib
import json

CASES=('single','new','truncate','extend','rewrite')
SOURCE='6330367c4a757236a8b68ee174923e5c47dcb3a2193ef5e407d8c7b321388111'

def extract(raw):
    if hashlib.sha256(raw).hexdigest()!=SOURCE:
        raise ValueError('console hash')
    lines=raw.decode('ascii',errors='replace').splitlines()
    markers=[line for line in lines if line.startswith(('interrupted ','early ','normal ','PASS-CYCLE ','VERIFIED LDMIA-U services','FINISH rc='))]
    if markers[-2:]!=['VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0']:
        raise ValueError('closure')
    tables={}
    for line in lines:
        if line.startswith('frame-begin '):
            key=line.split()[1]
            tables[key]={}
        if line.startswith(('io ','proc3 ')):
            label,*values=line.split()
            tables[key][label]=list(map(int,values))
    return dict(sha256=SOURCE,markers=markers,frames=tables)

def verify(data):
    markers=data['markers']
    if data['sha256']!=SOURCE or [m for m in markers if 'RESTORED' in m]!=[
            f'{case} RESTORED 0 256' for case in ('interrupted','early','normal')]:
        raise ValueError('baseline')
    for line in ('interrupted TAKEOVER 0 0','early EOF 0 0','normal FINAL_OK 0 0'):
        if line not in markers: raise ValueError(line)
    rows=[]
    for i,case in enumerate(CASES,1):
        a,b=[data['frames'][f'nfs-{i}-{side}'] for side in ('before','after')]
        w=b['io'][1]-a['io'][1]
        if a['proc3'][0]!=22 or b['proc3'][0]!=22: raise ValueError('proc3')
        writes,commits=[b['proc3'][n+1]-a['proc3'][n+1] for n in (7,21)]
        expected=(262144,1,0) if i==1 else (16777253,65,1)
        if (w,writes,commits)!=expected or f'normal DRAINED {i} 256' not in markers:
            raise ValueError(case)
        rows.append((case,w,writes,commits))
    return rows

if __name__=='__main__':
    data=extract(Path(sys.argv[1]).read_bytes())
    verify(data)
    print(json.dumps(data,indent=2,sort_keys=True))
