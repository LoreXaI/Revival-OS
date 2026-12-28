# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify exactly one bounded guest series and its veto cases, fail closed."""
import hashlib
import json
from pathlib import Path
import re,sys
def sha(f):
    with f.open('rb') as src: return hashlib.file_digest(src,'sha256').hexdigest()
def need(x,msg):
    if not x: raise ValueError(msg)
def record_header(line,i,a,rc):
    m=re.fullmatch(r'ROW %s %s ([0-9]+) ([0-9]+) %s'%(i,a,rc),line)
    need(m,line)
    t0,t1=map(int,m.groups())
    need(0<t0<t1,'span')
    return t0,t1
def check(raw):
    lines=iter(x[4:] for x in raw.decode('ascii').splitlines() if x.startswith('M96 '))
    need(next(lines)=='BOOT 6.12.119-arm926-md-lab armv5tejl','guest')
    series={}
    veto={}
    spaces={}
    for mode in ('bad-dir','bad-elf','bad-flags','eof','wrong-order','corrupt','cold','warm'):
        need(next(lines)=='RUN '+mode,'order')
        if not mode.startswith('bad'):
            dev,ino,size,blocks=map(int,re.fullmatch(r'READY (\d+) (\d+) (\d+) (\d+)',next(lines)).groups())
            need(dev>0 and ino>0 and size==128<<20 and blocks>=262144,'fixture')
        if mode=='corrupt':
            record_header(next(lines),0,'N',2)
            v=json.loads(next(lines))
            need(v['ok'] is False and v['stage']=='content' and v['verified_B']==131072 and v['close_rc']==0,'corrupt')
        if mode in ('warm','cold'):
            series[mode]=[]
            last=0
            for i,a in enumerate('NNNSSN'):
                start,end=record_header(next(lines),i,a,0)
                data=json.loads(next(lines))
                need(data['schema']=='phy01-read-v1' and data['ok'] is True and data['arm']==a and data['verified_B']==134217728,'integrity')
                need(data['pre_pages']==(0 if mode=='cold' else 32768) and 0<=data['post_pages']<=32768,'cache')
                need(last<=start<=data['start_ns']<data['last_ns']<=data['closed_ns']<=end and data['cpu_ns']>0,'clocks')
                steps=data['step_ns']
                need(len(steps)==128 and min(steps)>0 and sum(steps)==data['last_ns']-data['start_ns'],'steps')
                last=end
                series[mode].append(dict(i=i,arm=a,verified_B=data['verified_B'],pre_pages=data['pre_pages'],post_pages=data['post_pages'],steps=len(steps)))
            need(next(lines)=='RELEASED','release')
        else:
            report=next(lines)
            need(re.fullmatch(r'VETO \d+ \d+ 0',report),'veto')
            veto[mode]=report
        a,b,c,d=map(int,re.fullmatch(r'SPACE (\d+) (\d+) (\d+) (\d+)',next(lines)).groups())
        need(a==b and c==d,'block/inode leak')
        spaces[mode]=[a,b,c,d]
    need(next(lines)=='CLOSED' and not list(lines),'closure')
    return dict(veto=veto,series=series,space=spaces)
def main(folder):
    pins=json.loads((folder/'inputs.json').read_text())
    for name in ('keeper','reader','corrupt','init'):
        need(sha(folder/'fs'/name)==pins['inputs'][name],'ELF')
    for tag,name in [('control','keeper.c'),('boot','init.c'),('harness','guest.py')]:
        need(sha(folder.parent/name)==pins['inputs'][tag],'source '+name)
    need(pins['payload']=='ed20bb07afae0eb24c543d6231a475f502ac679b98472b6f884cc11cf120d44d','payload')
    raw=(folder/'console.log').read_bytes()
    result=check(raw)
    for before,after in [(b'M96 RELEASED',b'M96 FAILED'),(b'M96 CLOSED',b''),(b'"verified_B":134217728',b'"verified_B":42'),(b'M96 ROW 1 N',b'M96 ROW 1 S'),(b'"pre_pages":0,',b'"pre_pages":1,')]:
        need(before in raw,'mutation')
        try: check(raw.replace(before,after,1))
        except (ValueError, StopIteration, AttributeError): continue
        raise ValueError('mutation accepted')
    result.update(functional_only=True,negative_reducer_cases=5,inputs=pins,log=sha(folder/'console.log'),audit=sha(folder/'fsck.log'))
    print(json.dumps(result,indent=2,sort_keys=True))
if __name__=='__main__': main(Path(sys.argv[1]).resolve())
