"""Decode the disposable arm926 buffer. No timings and no live values."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys


def need(x,reason):
    if not x:
        raise ValueError(reason)


def parse(root):
    data=(root/'run/console').read_bytes()
    pins=json.loads((root/'run/end.json').read_text())
    for name in ('console','start.json'):
        need(hashlib.sha256((root/'run'/name).read_bytes()).hexdigest()==pins[name],'digest')
    text=data.decode(errors='replace').replace('\r','')
    need('PASS-RA-UNIFIED\n' in text and 'FINISH rc=0' in text, 'guest')
    lines=text.splitlines()
    events=[[int(i) for i in line.split()[1:]] for line in lines if line.startswith('EV ')]
    long='BRIDGE-264-PASS' in lines
    need(0<len(events)<(12288 if long else 2048),'truncated')
    kernel=json.loads((root/'run/start.json').read_text())['boot']['kernel']
    need(kernel==('d04faa339e9ac6ea74ff84fb6cdcd96ff1ab2b51c11bb63f2caae11cca478645' if long else
                  '47cffa67c6936f363d361eb2ae9f67bfe0fa5bbc72ad92b0e33edea12b4deac1'),'guest identity')
    first=1024*1024*1024 if long else 0
    size=(264 if long else 40)*1024*1024
    mem=int(re.search(r'^MemTotal:\s+(\d+)',text,re.M)[1])
    s=text[text.index('MemTotal:'):text.index('EV 1 ')]
    ctr=re.findall(r'^RA mode=3 hits=(\d+) grant=(\d+) first=(\d+) breaks=(\d+) conflicts=0 other=0$',s,re.M)
    counters=max((list(map(int,row)) for row in ctr),key=lambda r:r[0])
    outstanding={}
    begins=[];ends=[];grants=[];resets=[];starts=[];breaks=[];markers=[]
    peak=0
    workers={}
    first_break_after_grant=[]
    expected=0
    observed_begin=0
    req=Counter()
    for k,p,x,n,target,start,ok,total in events:
        need(k in range(1,7),'kind')
        if k==1:
            workers.setdefault(p,len(workers))
            need(p not in outstanding,'duplicate')
            outstanding[p]=(x,n)
            begins.append((x,n))
            peak=max(peak,len(outstanding))
        if k==2:
            need(outstanding.pop(p)==(x,n),'READ result')
            ends.append((x,n))
        if k in (3,4,5,6):
            need(p in outstanding,'unattributed')
        if k==3:
            need(target==expected and total==len(grants),'marker state')
            if grants and len(first_break_after_grant)<2 and (target!=x or first_break_after_grant):
                first_break_after_grant.append([workers[p],x,target,ok,total])
            markers.append(x)
            req[n]+=1
        if k==4:
            breaks.append(x)
            expected=0
        if k==5:
            need(ok and target==expected and n<=32,'expected marker')
            expected=x+32
            if target!=x:
                observed_begin=x
                need(start==x,'wrong reset')
                if target:
                    resets.append([target,x])
                else:
                    starts.append(x)
                    # end of accepted marker
            need(start==observed_begin,'begin')
        if k==6:
            need(expected==x+32 and observed_begin==start,'grant state')
            expected=x+128
            need(total==len(grants)+1 and x>=start+4096 and target==x+128,'grant')
            grants.append(x)
    need(not outstanding and sorted(begins)==sorted(ends),'READ balance')
    cursor=first
    for x,n in sorted(begins):
        need(cursor==x and n>0,'hole, duplicate or overlap')
        cursor+=n
    need(cursor>=first+size,'short')
    need(counters==[len(markers),len(grants),grants[0] if grants else 0,len(breaks)],'counters')
    def back(a):
        return sum(x>y for x,y in zip(a,a[1:]))
    runs=[]
    for page in grants:
        if runs and page==runs[-1][0]+128*runs[-1][1]:
            runs[-1][1]+=1
        else:
            runs.append([page,1])
    need('BRIDGE-264-PASS' in lines if long else len(begins)==320,'dose')
    rpc=int(re.search(r'^\s+READ:\s+(\d+)',text,re.M)[1])
    need(rpc==len(begins),'mountstats')
    need(int(re.findall(r'^cache hits:\s+(\d+)',text,re.M)[-1])==rpc-1,'cache')
    need(int(re.findall(r'^allocations:\s+(\d+)',text,re.M)[-1])==1,'allocation')
    return dict(first_gap_context=first_break_after_grant,marker_req_pages=dict(req),grant_runs_page_count=runs,cache_hits=rpc-1,kernel=kernel,
        console=hashlib.sha256(data).hexdigest(),mem_KiB=mem,reads=len(begins),
        bytes_histogram=dict(Counter(n for x,n in begins)),excess_B=cursor-first-size,
        peak_reads=peak,read_backsteps=back(begins),reply_ready_backsteps=back(ends),
        marker_backsteps=back(markers),hits=counters[0],grants=len(grants),
        first_relative_page=grants[0]-first//4096 if grants else None,breaks=breaks,
        resets_without_break=resets,begin_after_zero=starts,
        grant_gaps=sorted(Counter(y-x for x,y in zip(grants,grants[1:])).items()))


if __name__=='__main__':
    print(json.dumps({Path(r).name:parse(Path(r)) for r in sys.argv[1:]},sort_keys=True,indent=2))
