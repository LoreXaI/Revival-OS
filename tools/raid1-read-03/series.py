"""Generate and replay patches in a fresh directory, verify ARM intermediate."""
import difflib
import hashlib
from pathlib import Path
import shlex
import subprocess as sp
import sys

from apply import render

def series(build, out):
    src = build/'original.c'
    before = src.read_bytes()
    if hashlib.sha256(before).hexdigest() != '415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147':
        raise ValueError('baseline')
    out.mkdir(mode=0o700)
    file = out/'mm/readahead.c'
    file.parent.mkdir()
    file.write_bytes(before)
    obj = build/'obj'
    # Replay only the compilation, with private dependency/object paths.
    command = (obj/'mm/.readahead.o.cmd').read_text().splitlines()[0]
    argv = shlex.split(command.split(' := ', 1)[1])
    if argv[-3:-1] != ['-o','mm/readahead.o'] or not argv[-1].endswith('/mm/readahead.c'):
        raise ValueError('unexpected kbuild rule')
    argv = [x for x in argv[:-2] if not x.startswith('-Wp,-MMD,')]
    previous = before.decode()
    for n,code in [('original',previous), ('0001-grow',render(previous,False)),
                   ('0002-adaptive',render(previous,True))]:
        if previous != code:
            patch = ''.join(difflib.unified_diff(previous.splitlines(True),code.splitlines(True),
                                                  'a/mm/readahead.c','b/mm/readahead.c'))
            (out/(n+'.patch')).write_text(patch)
            sp.run(['patch','-s','-p1','--batch','--fuzz=0'],cwd=out,input=patch.encode(),check=True)
            if file.read_text()!=code:
                raise ValueError(n)
            print(n,hashlib.sha256(patch.encode()).hexdigest())
        target = out/(n+'.o')
        sp.run(argv[:-1]+['-fmacro-prefix-map='+str(out)+'/=','-o',str(target),str(file)],cwd=obj,check=True)
        if n=='0002-adaptive' and (obj/'mm/readahead.o').read_bytes()!=target.read_bytes():
            raise ValueError('combined object')
        previous=code

if __name__=='__main__':
    series(*[Path(p).resolve() for p in sys.argv[1:]])
