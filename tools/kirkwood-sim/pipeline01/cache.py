# SPDX-License-Identifier: GPL-3.0-or-later
"""Inverse problem on missing 4 KiB pages. No inferred MD order or file layout."""
from collections import Counter
import json
from .replay import source,REF,DIR
from .services import PIN
from read04.first import require,sha

PAGES=264*256

def layout(pages,count,wide):
    # Abstract request slots, not a Linux state trace. In the wide case
    # budget 130 cold 32-page groups before the 1st large window at 4160.
    # An unmarked resident page is never counted as a submitted read.
    primer=130 if wide else 0
    cold=bytearray(PAGES)
    cold[:primer*32]=b'\1'*(primer*32)
    slots=[(32*i,32) for i in range(primer)]
    avg,plus=divmod(pages-primer*32,count-primer)
    assert 0<avg<=32 and avg+(plus!=0)<=32
    for i in range(count-primer):
        n=avg+(i<plus)
        if wide:
            p=primer*32+128*i
            # The only gap starts on the marker of the 512 KiB window.
            # A resident prefix and suffix do not require a disk request.
            start=p+96
            width=128
        else:
            p=start=96*i
            width=32
        assert p+width<=PAGES
        slots.append((p,width))
        cold[start:start+n]=b'\1'*n
    hist=Counter()
    for pos,width in slots:
        for chunk in cold[pos:pos+width].split(b'\0'):
            if chunk:
                hist[len(chunk)*4]+=1
    assert sum(hist.values())==count and sum(cold)==pages
    assert sum(n*x for n,x in hist.items())==4*pages
    return dict(cold_KiB=4*pages,requests=count,wide_windows=count-primer if wide else 0,
                fresh_markers=sum(cold[p+96] for p,w in slots if w==128),
                histogram_KiB=dict(sorted(hist.items())))

def reduce(row):
    members=row['members']
    left,right,md=(members[n] for n in ('rd0','rd1','md0'))
    assert left[2]+right[2]==md[2] and md[2]%8==0
    count=left[0]+right[0]
    pages=md[2]//8
    vm=row['vm']
    t=row['delivery_ns']
    pauses=[[i,round((b-a)/1e6,4)] for i,(a,b) in enumerate(zip([0]+t,t),1) if b-a>=350000000]
    # At most k full requests if every other request has >= one page,
    # subject to page-aligned data, 512 KiB max and no other work.
    result=dict(pages=pages,reads=count,md_reads=md[0],merges=left[1]+right[1],
                sectors=[left[2],right[2]],writes=[left[6],right[6]],
                mean_KiB=4*pages/count if count else None,
                full512_max=(pages-count)//127,irq=row['irq'],stalls=pauses,
                tcp=row['tcp'],refault=vm['workingset_refault_file'],steal_direct=vm['pgsteal_direct'],
                steal_kswapd=vm['pgsteal_kswapd'],
                allocstall=vm['allocstall_movable']+vm['allocstall_normal'])
    if row['test'] in ('bdi-1-128','bdi-2-256'):
        require(count==md[0]==row['irq'] and not result['merges'],'read counters')
        require(result['refault']==pages,'physical correspondence')
        result['compatible']=[layout(pages,count,w) for w in (False,True)]
        # Uniform placement without replacement: first page cold, or hot predecessor followed by
        # a cold page. Exact expectation conditional on count of cold pages.
        result['random_runs_expected']=round(pages*(PAGES-pages+1)/PAGES,2)
    return result

def replay():
    raw=source(REF,DIR+'grow512-191/nfs-read-01b-v1/data.json')
    require(sha(raw)==PIN,'data')
    return {r['test']:reduce(r) for r in json.loads(raw)
            if r['test'].startswith('bdi-') or 'cold' in r['test']}

if __name__=='__main__':
    print(json.dumps(replay(),sort_keys=True,indent=1))
