# SPDX-License-Identifier: GPL-3.0-or-later
"""Force one veto on a mature stream in the guest only. No injected veto in object."""
from pathlib import Path
from unittest.mock import patch
import json
import re
import sys
from .arm import advance, instrument, phase, build, digest, require

def realign(text):
    # Only for a known expected marker. Do not inflate ra->size in the fallback.
    old='reset:\n\tWRITE_ONCE(ra->grow_pages, 0);\n\treturn 0;'
    require(text.count(old)==1,'reset point')
    return text.replace(old,'''reset:
    /* The normal path advances by 32. Account for the 64 extra pages
     * only on withdrawal from an expected wide window. */
    if (credit == 4128 && ra->start == index &&
        ra->size == 32 && ra->async_size == 32)
        ra->start = index + 64;
    WRITE_ONCE(ra->grow_pages, 0);
    return 0;'''.replace('    ','\t'))

def variant(src,fixed):
    instrument(src)
    path=src/'mm/readahead.c'
    text=advance(path.read_text())
    if fixed:
        text=realign(text)
    point='/* Mounted whole md0 pins its disk.'
    require(text.count(point)==1,'veto injection')
    text=text.replace(point,'''if (credit == 4128 && index == 4192) {
        PIPE01(inode, "veto", index, credit, ra->start);
        goto reset;
    }
    '''.replace('    ','\t')+point)
    path.write_text(text)

def report(out):
    trial=out/'run0/trial'
    start=json.loads((trial/'start.json').read_text())
    pins=json.loads((out/'build.json').read_text())
    require(start['boot']['kernel']==pins['native'] and start['kit']['raid1.ko']==
            '6ec4adcdeb62b21182223669dc932e86866b778ee35932636e97f1283a3676b6','identity')
    for f,h in json.loads((trial/'end.json').read_text()).items():
        require(digest(trial/f)==h,f)
    raw=(trial/'console').read_bytes().decode().replace('\r','')
    require(not re.search(r'BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED',raw),'warning')
    for s in ['RA-RESTORED','PASS-READ03','VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0','System halted instead']:
        require(s in raw,s)
    rows=[]
    for kind in ('local','drain','queue','nfs'):
        for k in (128,256):
            body=raw.split(f'BEGIN {kind} {k}\n')[1].split(f'END {kind} {k}\n')[0]
            require('DATA-OK 20971520' in body,'payload')
            edges=[[s,int(i),int(a),int(b)] for s,i,a,b in
                   re.findall(r'^PLX \d+ (\w+) (\d+) (\d+) (\d+)$',body,re.M)
                   if 4096<=int(i)<=4352 and s in ('marker','grow','bio','veto','wait')]
            if kind in ('drain','queue') or (kind=='local' and k==128):
                require(['veto',4192,4128,4192] in edges,'expected veto')
            rows.append(dict(kind=kind,call_KiB=k,edges=edges))
    return dict(pins=pins,doses=rows,console=digest(trial/'console'))

if __name__=='__main__':
    mode,root,dest=sys.argv[1:4]
    root,out=Path(root),Path(dest)
    if mode=='object':
        old=(root/'src/mm/readahead.c').read_text()
        with patch.multiple(phase,OLD=old,NEW=realign(advance(old))):
            print(json.dumps(phase.build(root,out),indent=1,sort_keys=True))
    elif mode=='report':
        print(json.dumps(report(out),indent=1,sort_keys=True))
    else:
        require(mode in ('fixed','veto'),'mode')
        with patch.object(build,'patch',lambda s:variant(s,mode=='fixed')):
            build.build(root,out)
