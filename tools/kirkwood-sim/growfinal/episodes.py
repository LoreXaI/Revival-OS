# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent credit-episode analysis of the four sealed GF01 watch boots."""
from collections import Counter, namedtuple
import hashlib
import itertools
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RECEIPT = HERE.parents[2]/'wiki/docs/testing/evidence/grow-final-01/v1/guest.json'
Event = namedtuple('Event', 'kind pid fd index req pages size tail start prev credit')
CUT, STOP = 117*256, 264*256
PHASES = ((0,CUT), (CUT,STOP))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(ok, what):
    if not ok:
        raise ValueError(what)


def event(line):
    kind,*vals = line.split()
    return Event(kind,*map(int,vals))


def summary(seq, lo, hi, windows, gaps, threshold):
    here = [x for x in seq if lo <= x.index < hi]
    # Nominal union, not the number of submitted or ultimately resident pages.
    end = lo
    useful = 0
    for start,stop in sorted(windows):
        useful += max(0, min(stop,hi)-max(end,start))
        end = max(end,stop)
    drops = Counter()
    discarded = 0
    for x,y in zip(seq,seq[1:]):
        if lo<=x.index<hi and x.kind not in 'CG' and x.credit and y.credit==0:
            drops[x.kind] += 1
            if x.credit<threshold:
                discarded += (x.credit&~3)//32
    # Application intervals are indexed by useful MiB, independent of the
    # marker clock. No wall-clock attribution of a pause to a given event.
    segment = gaps[lo//256:hi//256]
    return dict(events=dict(Counter(x.kind for x in here)), resets=dict(drops),
                lost_increments=discarded, nominal_wide_useful_pages=useful,
                max_C_run=max((len(list(group)) for k,group in
                    itertools.groupby(here,lambda x:x.kind) if k=='C'),default=0),
                elapsed_ns=sum(segment),max_gap_ns=max(segment))


def episode(seq, early, gaps, threshold=4096):
    check(len({x.fd for x in seq})==1 and seq[0].kind=='I' and
          sum(x.kind=='I' for x in seq)==1,'single server state')
    check(all(0 <= x.index < STOP for x in seq),'outside dose')
    check(len(gaps)==264,'gaps')
    runs=[]
    windows=[]
    pre=[]
    for kind,it in itertools.groupby(enumerate(seq),lambda v:v[1].kind):
        if kind not in 'GC':
            continue
        chunk=list(it)
        first,u=chunk[0]
        last,v=chunk[-1]
        following=seq[last+1] if last+1<len(seq) else None
        if kind=='C':
            check(all(x.credit==u.credit+i*32 and x.credit<threshold and
                      x.index==u.index+i*32 for i,(_,x) in enumerate(chunk)),'increment')
            pre.append([u.index,len(chunk),u.credit,following.kind if following else '-'])
            continue
        check(u.credit==threshold,'fresh grant')
        prev=None
        for _,x in chunk:
            check(x.pages==x.size==x.tail==32 and x.index==x.start and
                  0<=x.index-x.prev<=32 and 1<=x.req<=32,'shape')
            check(x.credit==(threshold+32 if early and prev else threshold),'wide state')
            start=x.index+(64 if x.credit==threshold+32 else 32)
            if prev:
                check(start==prev,'continuous issuance')
            prev=start+128
            windows.append((start,prev))
        row=dict(first=u.index,last=v.index,grants=len(chunk))
        if following:
            x=following
            check(x.credit>=threshold,'maturity')
            row['loss']=dict(kind=x.kind,index=x.index,req=x.req,start=x.start,prev=x.prev,
                             same_worker=x.pid==v.pid,credit=x.credit,
                             delta_from_last_issue=x.index-(prev-128),
                             delta_from_expected=x.index-x.start)
            if last+2<len(seq):
                row['loss']['next_credit']=seq[last+2].credit
        runs.append(row)
    for a,b in zip(runs,runs[1:]):
        a['reentry_pages']=b['first']-a['loss']['index']
    if 'loss' in runs[-1]:
        runs[-1]['censored_pages']=STOP-runs[-1]['loss']['index']
    before,after=[summary(seq,lo,hi,windows,gaps,threshold) for lo,hi in PHASES]
    # Guard counters include zeroes to distinguish evidence from omission.
    branches=Counter(x.kind for x in seq)
    check(sum(v['grants'] for v in runs)==branches['G'],'coverage')
    return dict(openings=branches['I'],workers=len({x.pid for x in seq if x.kind!='I'}),
                guards={k:branches[k] for k in 'UML'},before=before,after=after,
                grants=runs, increments=pre,
                nominal_tail_pages=sum(max(0,b-max(a,STOP)) for a,b in windows))


def report(root):
    archive=json.loads(RECEIPT.read_text())
    out={}
    for mode,sets in archive['modes'].items():
        old=sets['record']
        folder=root/mode/'record'
        for path,pin in old['inputs'].items():
            check(sha(folder/path)==pin,path)
        for f in ('readahead','filemap'):
            check(sha(folder.parent/f'base/source/mm/{f}.c')==old['kernel'][f+'.c'],'source')
        check(sha(folder/'probe.c')==sha(HERE/'long.c'),'oracle')
        text=(folder/'trial/console').read_bytes().decode().replace('\r','')
        doses=re.findall(r'^GF (.+?)\n(.*?)^DONE \1$',text,re.S|re.M)
        check([k for k,_ in doses]==['disk 128','long 128','swap 128','long 256'],'order')
        rows={}
        for key,body in doses:
            oldrow=old['rows'][key]
            check('DATA-OK 276824064' in body,'digest')
            seq=[event(x) for x in re.findall(r'^EV (.*)$',body,re.M)]
            check(len(seq)==int(re.search(r'^TRACE (\d+)$',body,re.M)[1])<=8192,'bounds')
            check([x.index for x in seq if x.kind=='G']==oldrow['grants'],'archived grant positions')
            gaps=list(map(int,re.findall(r'^GAP (\d+)$',body,re.M)))
            check(sum(gaps)==oldrow['elapsed_ns'],'duration')
            r=episode(seq,mode.startswith('E'),gaps)
            check(r['after']['events'].get('G',0)==oldrow['after_117'],'cut')
            r['whole_counters']=dict(zip(archive['counters'].split(),oldrow['counters'],strict=True))
            rows[key]=r
        out[mode]=dict(console=old['inputs']['trial/console'],rows=rows)
    nfs=[r for m in out.values() for k,r in m['rows'].items() if k!='disk 128']
    losses=[v['loss'] for r in nfs for v in r['grants'] if 'loss' in v]
    totals=dict(mature_interruptions=len(losses),
                reset_after_cut=dict(sum((Counter(r['after']['resets']) for r in nfs),Counter())),
                sync=sum(x['kind']=='S' for x in losses),
                same_worker=sum(x['same_worker'] for x in losses),
                prev_equal=sum(x['prev']==x['index'] for x in losses),
                short_req=sum(x['req']<16 for x in losses),
                to_zero=sum(x.get('next_credit')==0 for x in losses),
                before_expected=sum(x['delta_from_expected']<0 for x in losses),
                previous_tail=sum(-(64 if x['credit']==4128 else 32)<=x['delta_from_last_issue']<0
                                  for x in losses),
                current_window=sum(0<=x['delta_from_last_issue']<128 for x in losses))
    return dict(nfs=totals,source=sha(RECEIPT),unit='4 KiB pages',cut=CUT,stop=STOP,
                increments='first_page count incoming_credit next_event',modes=out)


if __name__=='__main__':
    print(json.dumps(report(Path(sys.argv[1])),sort_keys=True,separators=(',',':')))
