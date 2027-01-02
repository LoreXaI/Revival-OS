# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare one H3 translation unit from a trusted private Kbuild tree. No linking."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
from difflib import unified_diff

SHA = '24098c65c64b1806d030283ae55d01679f986da3b61c9c47dff6a5fc217e9def'
CONFIG = 'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06'
DIRECT = 'READ_ONCE(inode_to_bdi(inode)->ra_pages)'
BDI = 'struct backing_dev_info *bdi = inode_to_bdi(ractl->mapping->host);'


def variants(src):
    assert src.count(DIRECT)==src.count(BDI)==1
    lazy = src.replace('\t'+BDI+'\n','').replace(
        'if (req_size > max_pages && bdi->io_pages > max_pages)\n\t\tmax_pages = min(req_size, bdi->io_pages);',
        'if (req_size > max_pages) {\n\t\t'+BDI+'\n\n\t\tif (bdi->io_pages > max_pages)\n\t\t\tmax_pages = min(req_size, bdi->io_pages);\n\t}')
    assert lazy.count(BDI) == 1 and lazy != src
    for name, body in [('ref',src),('lazy',lazy)]:
        yield name, body
        yield 'direct' if name=='ref' else 'both', body.replace(DIRECT,'READ_ONCE(sb->s_bdi->ra_pages)')


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def run(tree,out):
    obj = tree/'obj'
    source = tree/'src/mm/readahead.c'
    assert digest(source)==SHA and digest(obj/'.config')==CONFIG
    line = (obj/'mm/.readahead.o.cmd').read_text().splitlines()[0]
    args = shlex.split(line.split(' := ',1)[1])
    assert args[-3:]==['-o','mm/readahead.o',str(source)] and args[1]=='-Wp,-MMD,mm/.readahead.o.d'
    tools = args[0].removesuffix('gcc')
    out.mkdir()
    data = {}
    src = source.read_text()
    for name, body in variants(src):
        root = out/name
        (root/'mm').mkdir(parents=True)
        f = root/'mm/readahead.c'
        f.write_text(body)
        binary = f.with_suffix('.o')
        args[1] = '-Wp,-MMD,'+str(f.with_suffix('.d'))
        cmd = args[:-3]+[f'-fmacro-prefix-map={root}/=', '-o',str(binary),str(f)]
        subprocess.run(cmd,cwd=obj,check=True)
        if name=='ref':
            assert binary.read_bytes()==(obj/'mm/readahead.o').read_bytes()
        else:
            (root/'change.patch').write_text(''.join(unified_diff(src.splitlines(True),
                body.splitlines(True),'a/mm/readahead.c','b/mm/readahead.c')))
        dis = subprocess.check_output([tools+'objdump','-dr',binary],text=True)
        (root/'code.S').write_text(dis)
        sizes = subprocess.check_output([tools+'nm','-S','--size-sort',binary],text=True)
        symbols = {k:int(n,16) for n,k in re.findall(r'^[0-9a-f]+ ([0-9a-f]+) [tT] (\S+)',sizes,re.M)}
        data[name] = dict(source=digest(f),object=digest(binary),symbols=symbols,
                          text=int(subprocess.check_output([tools+'size',binary]).splitlines()[1].split()[0]),
                          inode_to_bdi_sites=dis.count('R_ARM_CALL\tinode_to_bdi'))
    for name in ('ref','lazy'):
        body = (out/name/'mm/readahead.c').read_text()
        start = body.index('static unsigned long ractl_max_pages(')
        (out/(name+'.inc')).write_text(body[start:body.index('\n}',start)+2]+'\n')
    subprocess.run(['cc','-O2','-Wall','-Werror','-I',out,Path(__file__).with_name('limits.c'),
                    '-o',out/'limits'],check=True)
    check = json.loads(subprocess.check_output([out/'limits']))
    return dict(config=CONFIG,host_check=check,compiler=subprocess.check_output([args[0],'-dumpfullversion'],text=True).strip(),
                unit='bytes, static call sites',results=data)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('checks required')
    print(json.dumps(run(*(Path(x).resolve() for x in sys.argv[1:])),indent=2,sort_keys=True))
