from pathlib import Path
import hashlib
import json
import re
import sys


def reduce(path):
    raw=path.read_bytes()
    text=raw.decode(errors='replace').replace('\r','')
    if 'PASS-MATRIX' not in text or re.search('BUG:|WARNING: CPU:|Oops:|panic -|FAIL line', text):
        raise ValueError('incomplete')
    rows=[]
    for part in text.split('\nMATRIX ')[1:]:
        ra,kb,mode=part.splitlines()[0].split()
        if 'DATA32 '+mode+' OK' not in part:
            raise ValueError('integrity')
        record=dict(md_KiB=int(ra),region_KiB=int(kb),mode=mode,useful_MiB=32)
        for disk in ('sdb','sdc'):
            a,b=[list(map(int,re.search('^'+k+' '+disk+r' +([0-9 ]+)$',part,re.M)[1].split()))
                 for k in ('PRE','POST')]
            if a[8] or b[8] or b[0]<a[0] or b[2]<a[2]:
                raise ValueError('scope')
            record[disk]=dict(reads=b[0]-a[0],sectors=b[2]-a[2])
        record['total_sectors']=sum(record[d]['sectors'] for d in ('sdb','sdc'))
        record['total_reads']=sum(record[d]['reads'] for d in ('sdb','sdc'))
        if record['total_sectors'] < 65536:
            raise ValueError('not cold')
        rows.append(record)
    expected=[(128,0,'native'),(128,4096,'native'),(128,4096,'stream'),
              (128,0,'stream'),(512,0,'native'),(1024,0,'native'),
              (1024,4096,'native'),(8192,0,'native'),(8192,4096,'native'),
              (128,0,'native')]
    if [(r['md_KiB'],r['region_KiB'],r['mode']) for r in rows]!=expected:
        raise ValueError('coverage')
    return dict(console=hashlib.sha256(raw).hexdigest(),fit_allowed=False,
                overlap_measured=False,rows=rows)


if __name__=='__main__':
    print(json.dumps(reduce(Path(sys.argv[1])),indent=2,sort_keys=True))
