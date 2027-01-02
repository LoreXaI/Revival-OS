# SPDX-License-Identifier: GPL-3.0-or-later
"""One additional long trace per variant. Exclude VFS calls and per-I/O logging."""
from pathlib import Path
import sys
from unittest.mock import patch
from .variants import MODES, guest, instrument, sub, require
from . import sustained

def trace(src,mode):
    instrument(src,mode)
    f=src/'mm/readahead.c'
    s=sub(f.read_text(),'align_log[4096]', 'align_log[8192]')
    s=sub(s,'if (!align_on || !m ||',"if (!align_on || kind == 'P' || kind == 'B' || !m ||")
    s=sub(s,'i_size_read(m->host) != (40U << 20)', 'i_size_read(m->host) != (272U << 20)')
    f.write_text(s)

def record(root,build,dest):
    old=sustained.sub
    def specialize(s,point,replacement):
        if point=='larger if suite == \'write\'':
            services=dest/'services.sh'
            body=services.read_text()
            a=body.index('for size in 128 256; do')
            b=body.index('dose swap 128',a)
            services.write_text(body[:a]+'''dose long 128
grep 'READ:' /proc/self/mountstats
'''+body[b:])
        return old(s,point,replacement)
    with patch.object(sustained,'sub',specialize):
        sustained.run(root,build,dest)

if __name__=='__main__':
    cmd,r,o,m=sys.argv[1:]
    require(m in MODES,'mode')
    root,out=Path(r),Path(o)/m
    if cmd=='build':
        with patch.object(guest.build,'patch',lambda s:trace(s,m)):
            guest.build.build(root,out)
    elif cmd=='record':
        record(root,out,out/'record')
    else:
        raise ValueError(cmd)
