# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline negative control. Never link the shifted-start object."""
import json
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys
from difflib import unified_diff
from read04.object_arm import digest, CONFIG, SHA
from read04.first import require

CMD='5642215c781e527adf83f194b808d6c645160999aa68ed940e0c5242dc405d9f'
OLD='if (credit < 4096) {'
NEW='if (credit < 4096 || (credit == 4096 && !(index & 32))) {'

def build(tree, out):
    src=tree/'src/mm/readahead.c'
    obj=tree/'obj'
    cmd=obj/'mm/.readahead.o.cmd'
    require(digest(src)==SHA and digest(obj/'.config')==CONFIG and digest(cmd)==CMD, 'private H3')
    args=shlex.split(cmd.read_text().splitlines()[0].split(' := ',1)[1])
    require(args[-3:]==['-o','mm/readahead.o',str(src)] and args[1]=='-Wp,-MMD,mm/.readahead.o.d','Kbuild')
    tool=args[0].removesuffix('gcc')
    out.mkdir()
    original=src.read_text()
    require(original.count(OLD)==1,'target')
    modified=original.replace(OLD,NEW)
    diff=''.join(unified_diff(original.splitlines(True),modified.splitlines(True),
                              'a/mm/readahead.c','b/mm/readahead.c'))
    (out/'phase.patch').write_text(diff)
    result=dict(cmd=CMD,config=CONFIG,compiler=digest(Path(args[0])),patch=diff)
    for name,body in [('ref',original),('phase',modified)]:
        path=out/name
        (path/'mm').mkdir(parents=True)
        f=path/'mm/readahead.c'
        f.write_text(body)
        binary=f.with_suffix('.o')
        args[1]='-Wp,-MMD,'+str(f.with_suffix('.d'))
        sp.run(args[:-3]+[f'-fmacro-prefix-map={path}/=', '-o',binary,f],cwd=obj,check=True)
        if name=='ref':
            require(binary.read_bytes()==(obj/'mm/readahead.o').read_bytes(),'H3 parity')
        dis=sp.check_output([tool+'objdump','-dr','readahead.o'],cwd=f.parent,text=True)
        (path/'asm.txt').write_text(dis)
        text,data,bss=map(int,sp.check_output([tool+'size',binary],text=True).splitlines()[-1].split()[:3])
        result[name]=dict(text=text,data=data,bss=bss,source=digest(f),binary=digest(binary),
                          disasm=digest(path/'asm.txt'),static_bcond=len(re.findall(
                          r'\tb(?:eq|ne|cs|cc|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)\s',dis)))
    return result

if __name__=='__main__':
    print(json.dumps(build(*(Path(a).resolve() for a in sys.argv[1:])),sort_keys=True,indent=2))
