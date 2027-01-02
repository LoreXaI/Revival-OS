# SPDX-License-Identifier: GPL-3.0-or-later
"""Reuse PIPELINE-01's mincore, byte oracle and independent BIO coverage check."""
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch
from pipeline01.arm import build, cache_reduce
from .withdraw import realign, advance, instrument, require

def fixed(src):
    instrument(src)
    path=src/'mm/readahead.c'
    path.write_text(realign(advance(path.read_text())))

def dose(body,kind,request,offset):
    require('DATA-OK 20971520' in body,'payload')
    markers=re.findall(r'PLX \d+ marker (\d+) (\d+) (\d+)',body)
    require(markers and not re.search(r'PLX \d+ end \d+ [1-9]',body),'read errors')
    for p,a,b in re.findall(r'PLX \d+ grow (\d+) (\d+) (\d+)',body):
        require(int(a)-int(p) in (32,96) and int(b)==int(a)+32,'renewal')
    return dict(markers=len(markers),req_pages=sorted({int(x[2]) for x in markers}))

if __name__=='__main__':
    mode,a,b=sys.argv[1:]
    if mode=='build':
        with patch.object(build,'patch',fixed):
            build.build(Path(a),Path(b))
    else:
        require(mode=='report','mode')
        with patch.object(cache_reduce,'dose',dose):
            print(json.dumps(cache_reduce.report(Path(a),Path(b)),sort_keys=True,indent=1))
