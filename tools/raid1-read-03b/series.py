"""Generate independent H3 diffs and compile using the exact Kirkwood command."""
import difflib, hashlib, json, shlex, subprocess, sys
from pathlib import Path
from apply import render,header
import compact

def main(build,out):
    obj=build/'obj'
    out.mkdir(mode=0o700)
    line=(obj/'mm/.readahead.o.cmd').read_text().splitlines()[0]
    argv=shlex.split(line.split(' := ',1)[1])
    if argv[-3:-1]!=['-o','mm/readahead.o'] or not argv[-1].endswith('/mm/readahead.c'):
        raise ValueError('kbuild')
    tool=argv[0].removesuffix('gcc')
    flags=[a for a in argv[1:-3] if not a.startswith('-Wp,-MMD,')]
    raw=(build/'original.c').read_text()
    h=(build/'original.h').read_text()
    ra='mm/readahead.c'
    fs='include/linux/fs.h'
    first={ra:raw,fs:h}
    stats={}
    for name in ('original','native','bounded','near','compact','trial','diag'):
        root=out/name
        root.mkdir()
        (root/'drivers').symlink_to((build/'src/drivers').resolve())
        code=first if name=='original' else {ra:render(raw,name=='diag',name!='native',name=='near'),fs:header(h)}
        if name in ('compact','trial'):
            code[ra]=compact.render(raw,name=='trial')
        patch=''
        for path in first:
            f=root/path
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_text(first[path])
            patch+=''.join(difflib.unified_diff(first[path].splitlines(True),code[path].splitlines(True),'a/'+path,'b/'+path))
        if patch:
            (out/(name+'.patch')).write_text(patch)
            subprocess.run(['patch','-s','-p1','--batch','--fuzz=0'],cwd=root,input=patch.encode(),check=True)
        if any((root/p).read_text()!=code[p] for p in code):
            raise ValueError(name)
        target=out/(name+'.o')
        subprocess.run([argv[0],'-I'+str(root/'include')]+flags+['-fmacro-prefix-map='+str(root)+'/=','-o',str(target),str(root/ra)],cwd=obj,check=True)
        if name=='diag' and (obj/'mm/readahead.o').read_bytes()!=target.read_bytes():
            raise ValueError('diagnostic object mismatch')
        sizes=subprocess.check_output([tool+'size',target],text=True).splitlines()[1].split()
        text=subprocess.check_output([tool+'size','-A',target],text=True)
        t=sum(int(l.split()[1]) for l in text.splitlines() if l.startswith('.text '))
        stats[name]=dict(text=t,alloc_ro=int(sizes[0]),data=int(sizes[1]),bss=int(sizes[2]),
            added_nonempty=sum(l.startswith('+') and not l.startswith('+++') and bool(l[1:].strip()) for l in patch.splitlines()),
            sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    print(json.dumps(stats,indent=2))
if __name__=='__main__':
    main(*[Path(n).resolve() for n in sys.argv[1:]])
