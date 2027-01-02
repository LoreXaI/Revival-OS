# SPDX-License-Identifier: GPL-3.0-or-later
"""Build once per missing threshold and reuse both sealed ARM926 test suites."""
from pathlib import Path
from unittest.mock import patch
import sys
import json
from . import shorter, previews, useful, m1_guest

ADDED = ('M2','M4','M8')


def build(root,out,mode):
    for long in (False,True):
        dest = out/'scope'/mode if long else out/mode
        with patch.object(shorter.guest.build,'patch',
                          lambda src:shorter.guest_source(src,long,8*int(mode[1:]))):
            shorter.guest.build.build(root,dest)


if __name__ == '__main__':
    cmd,r,x,m=sys.argv[1:]
    root,out=Path(r),Path(x)
    if cmd=='extras':
        report=m1_guest.report(out)
        data=json.loads((out/'guest.json').read_text())
        for name in ADDED:
            report['brief'][name]=m1_guest.reduce(out/name/'cut',data['added'][name]['brief'])
        md=m1_guest.md.reduce(out/'md/M2','M2',lambda _,ev:m1_guest.native_md.geometry('NE',ev))
        if md['build']['sources']['mm/readahead.c']!=data['added']['M2']['brief']['kernel']['readahead.c']:
            raise ValueError('M2 source')
        report['md']={'M1':report['md'],'M2':md}
        print(json.dumps(report,indent=2,sort_keys=True))
    elif cmd=='md' and m=='M2':
        m1_guest.md.boot(root,out,out/'md',m)
    elif m not in ADDED:
        raise ValueError(m)
    elif cmd=='build':
        build(root,out,m)
    elif cmd=='brief':
        previews.run(root,out,out,m)
    elif cmd=='use':
        useful.run(root,out/'scope'/m)
    elif cmd=='cut':
        m1_guest.run(root,out/m,out/m/'cut')
    else:
        raise ValueError(cmd)
