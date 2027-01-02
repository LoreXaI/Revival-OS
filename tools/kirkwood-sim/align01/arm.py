# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated A/B on the same GROW512 sources and the PIPELINE-01 guest."""
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch
from pipeline01 import phase
from pipeline01.arm import build, guest
from read04.mdcheck.replay import digest, require

BEFORE='ra->start = index + 128;\n\t\tdo_page_cache_ra(ractl, 128, 32);'
AFTER=BEFORE.replace('128','64')
instrument=build.patch

def shorter(src):
    instrument(src)
    path=src/'mm/readahead.c'
    text=path.read_text()
    for old,new in zip(BEFORE.splitlines(), AFTER.splitlines(),strict=True):
        require(text.count(old)==1,old)
        text=text.replace(old,new)
    path.write_text(text)

def advance(text):
    """Reuse the existing sequential credit. Keep size and async_size native."""
    for old,new in [
        ('static noinline bool grow512(', 'static noinline unsigned int grow512('),
        ('((loff_t)index + 160)', '((loff_t)index + 224)'),
        ('return true;\n\nreset:\n\tWRITE_ONCE(ra->grow_pages, 0);\n\treturn false;',
         """/* The first wide grant follows 32 pages, later ones follow 96. */
    if (credit == 4096) {
        WRITE_ONCE(ra->grow_pages, 4128);
        return 32;
    }
    return 96;

reset:
    WRITE_ONCE(ra->grow_pages, 0);
    return 0;""".replace('    ','\t')),
        ('pgoff_t expected, start;', 'pgoff_t expected, start;\n\tunsigned int tail;'),
        ('else if (grow512(ractl, req_count)) {','else if ((tail = grow512(ractl, req_count))) {'),
        ('ractl->_index = index + 32;', 'ractl->_index = index + tail;'),
        ('ra->start = index + 128;', 'ra->start = ractl->_index + 32;'),
        ('do_page_cache_ra(ractl, 128, 32);', 'do_page_cache_ra(ractl, 128, 96);')]:
        require(text.count(old)==1,old)
        text=text.replace(old,new)
    return text

def earlier(src):
    instrument(src)
    path=src/'mm/readahead.c'
    path.write_text(advance(path.read_text()))

def report(out,early=False):
    rows=[]
    pins=json.loads((out/'build.json').read_text())
    require(digest(out/'base/source/mm/readahead.c')==pins['readahead.c'],'source')
    for offset in (0,32):
        trial=out/f'run{offset}'/'trial'
        start=json.loads((trial/'start.json').read_text())
        for fn,pin in json.loads((trial/'end.json').read_text()).items():
            require(digest(trial/fn)==pin,fn)
        require(start['boot']['kernel']==pins['native'] and start['kit']['raid1.ko']==
                '6ec4adcdeb62b21182223669dc932e86866b778ee35932636e97f1283a3676b6','kernel/md')
        raw=(trial/'console').read_bytes().decode().replace('\r','')
        require(not re.search(r'BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED',raw),'warning')
        for token in ['RA-RESTORED','PASS-READ03','VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0','System halted instead']:
            require(token in raw,token)
        doses=[]
        for kind in ('local','drain','queue','nfs'):
            for kib in (128,256):
                body=raw.split(f'BEGIN {kind} {kib}\n')[1].split(f'END {kind} {kib}\n')[0]
                require('DATA-OK 20971520' in body,'payload')
                edges=[int(u) for u in re.findall(r'^EDGE \d+ \d+ (\d+) \d+$',body,re.M)]
                require(edges==list(range(3840+offset,4864+offset,kib//4)),'calls')
                events=[(s,int(i),int(a),int(b)) for s,i,a,b in
                        re.findall(r'^PLX \d+ (\w+) (\d+) (\d+) (\d+)$',body,re.M)]
                growth=[i for s,i,a,b in events if s=='grow']
                def geometry(i,a,b):
                    if early:
                        return a-i in (32,96) and b==a+32
                    return a==i+32 and b==i+64
                require(events and all((s!='grow' or geometry(i,a,b)) and
                                       (s!='end' or not a) for s,i,a,b in events),'grant or status')
                bio=[a for s,i,a,b in events if s=='bio']
                if kind in ('drain','queue'):
                    if early:
                        require(len(growth)>=5 and 128 in bio,'no wide grant')
                        require(growth[1]-growth[0]==64 and [a-i for s,i,a,b in events if s=='grow']==[32]+[96]*(len(growth)-1),'tail sequence')
                        require(all(y-x==128 for x,y in zip(growth[1:],growth[2:])), 'spacing')
                    else:
                        require(len(growth)>6 and 64 in bio,'no sustained growth')
                doses.append(dict(path=kind,call_KiB=kib,growth=growth,bio_pages=bio))
        rpc=[int(x) for x in re.findall(r'^\s*READ:\s+(\d+)\s',raw,re.M)]
        require(len(rpc)==2,'READs')
        rows.append(dict(offset_KiB=offset*4,console=digest(trial/'console'),doses=doses,
                         read_ops=[rpc[0],rpc[1]-rpc[0]]))
    return dict(pins=pins,doses=rows)

if __name__=='__main__':
    mode,root,dest=sys.argv[1:4]
    root,out=Path(root),Path(dest)
    early='early' in sys.argv[4:]
    if mode=='build':
        with patch.object(build,'patch',earlier if early else shorter):
            build.build(root,out)
    elif mode=='boot':
        off=int(sys.argv[4])
        guest.run(root,out,out/f'run{off}',0,off//32)
    elif mode=='object':
        old=(root/'src/mm/readahead.c').read_text() if early else BEFORE
        with patch.multiple(phase,OLD=old,NEW=advance(old) if early else AFTER):
            print(json.dumps(phase.build(root,out),indent=1,sort_keys=True))
    elif mode=='report':
        print(json.dumps(report(out,early),indent=1,sort_keys=True))
    else:
        raise ValueError(mode)
