# SPDX-License-Identifier: GPL-3.0-or-later
"""Check only the storage component of prediction 3, from published bytes."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

REV = '57533379af53fffea9ebde1de5a56ec5072d38af'


def require(ok):
    if not ok:
        raise ValueError('RA-02 input or contrast')


def read(name, pin):
    rel = 'wiki/docs/testing/evidence/opt-02-phy/'+name
    data = (Path(sys.argv[1])/name).read_bytes() if len(sys.argv)>1 else (
        subprocess.check_output(['git', 'show', REV+':'+rel]))
    require(sha256(data).hexdigest() == pin)
    return json.loads(data)


def counts(frame):
    return {f[1]: list(map(int,f[2:])) for line in frame.splitlines()
            if (f:=line.split())[0] in ('disk','irq')}


def main():
    rows = read('v3/feroceon.json','09bc53293f44c859165fcef7c7ba7f2f3bca6dbd33e2fc73e7ab00edff9092be')
    short = read('v4/summary.json','15d7f1ee287b468ad1a549d6f8cd91458f6838202010f6dc4ba0d7b985180f22')
    out = []
    for i,(r,arm) in enumerate(zip(rows,'AAABBA',strict=True)):
        x = r['reader']
        require(x['ok'] and x['pre_pages']==0 and x['verified_B']==128*1024**2)
        require(r['row'].split()[:3]==['ROW',str(i),arm])
        a,b = counts(r['before']),counts(r['after'])
        delta = {k:[v-u for u,v in zip(a[k],b[k],strict=True)] for k in a}
        n = 1024 if arm=='A' else 512
        require(delta['md0'][:3]==delta['rd0'][:3]==[n,0,262144])
        require(delta['rd1'][:3]==[0,0,0] and delta['sata-kirkwood']==[0])
        require(delta['sata-7042']==[1032 if i==1 else n])
        require(delta['md0'][4]==(3 if i==1 else 0))
        out.append(dict(read_MiB=n/128,irq_MiB=delta['sata-7042'][0]/128,
                        MD_writes=delta['md0'][4], arm=arm))
    require(short['two_process']['delta_extra_kib']==512)
    print(json.dumps(dict(local_only=out,two_readers_extra_KiB=512),sort_keys=True))


if __name__ == '__main__':
    main()
