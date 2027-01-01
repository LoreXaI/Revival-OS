"""Recompute the guest's role, boot, deadline, generation and torn-write witnesses."""
from hashlib import sha256
import json
from pathlib import Path
import sys

def need(ok,key):
    if not ok:
        raise ValueError(key)

def sha(text):
    return sha256(text.encode()).hexdigest()

def validate(rows):
    stages=['start','cut','protect','resume','lost','return']
    need(list(rows)==stages,'order')
    need(len({r['boot'] for r in rows.values()})==6,'duplicate boot')
    need(len({r['mbr'] for r in rows.values()})==1,'partition map')
    need(rows['start']['p1']==rows['return']['p1']=='bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe','baseline')
    need(rows['cut']['p1']==rows['resume']['p1']==rows['lost']['p1'] and
         len({r['p1'] for r in rows.values()})==3,'layers')
    uuid='00000001000000020000000300000004'
    ids=['naa.50014ee201230000','naa.50014ee201230001']
    keys=' '.join(map(sha,ids))
    md=sha(uuid+' '+keys)
    start=1798772400
    prefix=f'1 {md} 1:3 {start+300} '
    pause=f'2 {md} 1:3 {start} {start+300}'
    sysroot='/run/smart-final-turn/sys'
    proofs={}
    for i,name in enumerate(stages):
        row=rows[name]
        j=row['journal']
        fields=j['plan'].split()
        need(row['starts']==(['sdb'] if i<4 else ['sdb','sdc']),name+' starts')
        array,b,c=(21,10,11) if not i else (30+i,50+i,70+i)
        raw=f'primary {sysroot}/array {uuid} raid1 {array} 44 '
        raw+=''.join(f' {sysroot}/block/sd{letter} {seq} {wwid}'
                     for letter,seq,wwid in zip('bc',(b,c),ids))
        need(row['bind']==([sha(raw)] if i in (0,3,4) else []),name+' generation')
        mem=f"{start} {row['boot']} {array} {b} {c} passed -"
        proofs[name]=prefix+mem
        if i<4:
            need(fields[1]=='1:3' and int(fields[4])+604800==1799377200 and
                 fields[10:13]==['in_progress',str(start+300),str(start)],name+' plan')
            need(j['pause']==(pause if i<3 else ''),name+' pause')
            need(j['members']==(rows['cut']['journal']['members'] if i==2 else mem),name+' members')
            seal=proofs[name]
            if i in (1,2):
                seal='2 '+' '.join(sha(proofs[k]+'\n') for k in ('start','cut'))
            need(j['park']==seal,name+' witness')
        else:
            need(j['members']==proofs['lost'][len(prefix):-1]+'passed',name+' 2/2')
            need(not j['pause'] and fields[4]=='0' and fields[10]==fields[15]=='passed'
                 and fields[17]==str(start) and j['coverage']==
                 f'1 {fields[14]} {start} {fields[16]} {keys}',name+' final')
    need(rows['return']['journal']==rows['lost']['journal'],'rollback')
    return 'PASS 6 boots, 3 roots, deadline 1799377200, interrupted rebind, protected rollback, 2/2'

if __name__=='__main__':
    print(validate(json.loads(Path(sys.argv[1]).read_text())))
