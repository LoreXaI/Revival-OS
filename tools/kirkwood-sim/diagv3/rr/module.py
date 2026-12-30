"""Reproduce the two Kirkwood modules using only a prepared, trusted V3 Kbuild."""
import hashlib
from pathlib import Path
import shlex
import subprocess as sp
import sys


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build(target, patch, work):
    src, obj = target/'src', target/'obj'
    md = Path('drivers/md')
    o = obj/md
    native = src/md/'raid1.c'
    check(sha(native)=='ecbacf2f132297f75130fde5dcd03d97db181f8ab1557c77afc153804efa3615','LDMIA-U')
    check(sha(patch)=='a739f33542e5c62194d48df776120ed30c1e446a128287f685a10e468bb01d1b','RR-LBA')
    check(sha(obj/'.config')=='e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06','config')
    check(sha(obj/'Module.symvers')=='daf240c89b4283916ac8cb6ac37858da63297f35cbfb91575d5b1247d50cf9fb','symvers')
    cmd = shlex.split((o/'.raid1.o.cmd').read_text().splitlines()[0].split(' := ')[1])
    check(cmd[-4:-1]==['-c','-o','drivers/md/raid1.o'] and cmd[-1].endswith('/drivers/md/raid1.c'), 'cmd')
    root = cmd[-1].removesuffix('/drivers/md/raid1.c')
    flags=[s.replace(root,str(src)) for s in cmd[:-4] if not s.startswith('-Wp,-MMD,')]
    cross=flags[0].removesuffix("gcc")
    work.mkdir(mode=0o700)
    exports=''.join(s for s in (obj/'Module.symvers').read_text().splitlines(True) if s.split()[2]!='drivers/md/raid1')
    (work/'exports').write_text(exports)
    for name,pin in [('U','ed2943928439275a0230b677c9e223c97c02a59ea23ac0ca16b8433390924051'),
                     ('RR','7f35b8d4b4c2f149cdc16ae8fd60f0d07eb71fab336b2a7f11623cf19bc0e101')]:
        wd=work/name
        dst=wd/md
        dst.mkdir(parents=True)
        code=dst/'raid1.c'
        code.write_bytes(native.read_bytes())
        if name=='RR':
            sp.run(['patch','-s','--fuzz=0','--forward','--batch','-p1','-i',patch],cwd=wd,check=True)
            check(sha(code)=='bd6052a0c627fc7e290baddbfcca8cac64d2e9bc4a7ad6e972d994b88048710a','patched')
        sp.run(flags+['-fmacro-prefix-map='+str(wd)+'/=','-c','-o',dst/'raid1.o',code],cwd=obj,check=True)
        sp.run([obj/'scripts/mod/modpost','-M','-E','-i',work/'exports',md/'raid1.o'],cwd=wd,check=True)
        check(sha(dst/'raid1.mod.c')==sha(o/'raid1.mod.c'),'dependencies')
        sp.run([cross+'ld','-r','-EL','-z','noexecstack','--no-warn-rwx-segments','--build-id=sha1','-T',
                obj/'scripts/module.lds','-o',md/'raid1.ko',md/'raid1.o',o/'raid1.mod.o',obj/'.module-common.o'],cwd=wd,check=True)
        final=work/(name+'.ko')
        sp.run([cross+'strip','--strip-debug',dst/'raid1.ko','-o',final],check=True)
        check(sha(final)==pin,'module '+name)
        print(name,sha(final))


if __name__ == '__main__':
    build(*(Path(p).resolve() for p in sys.argv[1:]))
