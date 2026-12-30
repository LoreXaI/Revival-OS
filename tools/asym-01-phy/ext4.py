"""Reduce page-identity ARM926 tests. Clean unmount is not a crash experiment."""
import hashlib
import json
from pathlib import Path
import sys

PINS={
    'guard1-01':'83fdd2554ba639bc600f9ebe5849a862be849160f393ce6b492e0db2c1d0cd32',
    'fault2-03':'afabc38b34e28ae54f3d1984364bac0fffd04ee45eb4cfd71292d76144d5bca4',
}

def check(value,why):
    if not value:
        raise ValueError(why)

def extract(directory):
    data={}
    for name,pin in PINS.items():
        raw=(directory/name/'run/console').read_bytes()
        check(hashlib.sha256(raw).hexdigest()==pin,'console')
        events=[line.strip() for line in raw.decode('ascii','replace').splitlines() if
                line.startswith(('ARM ','PATTERN V2 ','PART ','STATS ','PROBE ','RXTEST ','DONE ','RESET ',
                                 'VETO-BUSY','EXT4-REMOUNTED','RAM-CLOSED','VERIFIED LDMIA-U','FINISH rc='))]
        data[name]=dict(console=pin,events=events)
    return data

def verify(data):
    result={}
    for name,pin in PINS.items():
        e=data[name]['events']
        check(data[name]['console']==pin and e[-2:]==['VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0'],'closure')
        check(e.count('RESET 0 0 32768')==2 and e.index('VETO-BUSY')<e.index('EXT4-REMOUNTED')<e.index('RAM-CLOSED'),'restore')
        previous=[0]*5
        rows=[]
        for line in e:
            if line.startswith('PATTERN '):
                _,version,ident,turn,mode=line.split()
                check(version=='V2' and ident==('1' if name=='guard1-01' else '3'),'identity')
            if line.startswith('PART '): part=line.split()[1]
            if line.startswith('STATS '):
                values=list(map(int,line.split()[1:]))
                delta=[a-b for a,b in zip(values,previous,strict=True)]
                check(min(delta)>=0,'decreasing counter')
                previous=values
                rows.append([int(turn),int(mode),part,*delta])
        fault=name=='fault2-03'
        check(e.count('PROBE send 16777253 OK')==len(rows) and
              e.count('PROBE verify 16777253 OK')==2*len(rows)+(2 if fault else 5),'byte checks')
        if fault:
            check(rows==[[1,25,'first',4096,3902,0,1,0]] and 'RXTEST retry=1' in e and
                  'RXTEST zero=1 restored=1 private=1' in e,'injected error')
        else:
            check([r[4] for r in rows]==[0,0,4031,0,3966,0,0,0],'adoption')
        result[name]=rows
    return result

if __name__=='__main__':
    data=extract(Path(sys.argv[1]))
    verify(data)
    print(json.dumps(data,indent=2,sort_keys=True))
