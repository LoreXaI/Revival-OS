# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompile only raid1.o with the pinned GROW512 command. No linking, install or module."""
import json
from pathlib import Path
import shlex
import subprocess
import sys

from .first import require
from .object_arm import CONFIG, digest
from .mdcheck.replay import apply, PATCH

CMD = '9f9dbc694cb8173de47769b03f4a9ebbfc93713295e49f76831941948e12052e'


def run(tree, out):
    obj = tree/'obj'
    md = tree/'src/drivers/md'
    cmd = obj/'drivers/md/.raid1.o.cmd'
    require(digest(obj/'.config')==CONFIG and digest(cmd)==CMD, 'private Kbuild input')
    args = shlex.split(cmd.read_text().splitlines()[0].split(' := ',1)[1])
    require(args[-3:]==['-o','drivers/md/raid1.o',str(md/'raid1.c')] and
            args[1]=='-Wp,-MMD,drivers/md/.raid1.o.d', 'unexpected outputs')
    tools = args[0].removesuffix('gcc')
    out.mkdir()
    result = {}
    for kind in ['native',*sorted(PATCH)]:
        path = out/kind
        target = path/'drivers/md'
        target.mkdir(parents=True)
        src = apply(md,path,kind)
        f = target/'raid1.c'
        f.write_bytes(src.read_bytes())
        binary = target/'raid1.o'
        args[1] = '-Wp,-MMD,'+str(target/'.raid1.o.d')
        subprocess.run(args[:-3]+[f'-fmacro-prefix-map={path}/=', '-o',binary,f],cwd=obj,check=True)
        if kind=='native':
            require(binary.read_bytes()==(obj/'drivers/md/raid1.o').read_bytes(), 'binary parity')
        with (path/'code.S').open('wb') as asm:
            subprocess.run([tools+'objdump','-dr','raid1.o'],cwd=target,stdout=asm,check=True)
        text,data,bss = map(int,subprocess.check_output([tools+'size',binary],
                                  text=True).splitlines()[-1].split()[:3])
        result[kind] = dict(text=text, data=data, bss=bss, sha256=digest(binary),
                            source=digest(f), disasm=digest(path/'code.S'))
        for field in ('text','data','bss'):
            result[kind]['delta_'+field]=result[kind][field]-result['native'][field]
    return dict(cmd=CMD, config=CONFIG, compiler=digest(Path(args[0])), results=result)


if __name__ == '__main__':
    print(json.dumps(run(*(Path(s).resolve() for s in sys.argv[1:])),indent=2,sort_keys=True))
