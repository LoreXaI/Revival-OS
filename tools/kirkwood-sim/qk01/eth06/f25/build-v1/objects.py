"""Recompile the two archived Kbuild objects on temporary copies."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess as sp
import tempfile

TCP = Path('net/ipv4/tcp_output.c')
DRIVER = Path('drivers/net/ethernet/marvell/mv643xx_eth.c')
SOURCE = {
    TCP:'56ad53cbb1b75e39cf6ea350a907277ccb66a12ac2a96a96753a61a403e69ed1',
    DRIVER:'a894b9a0af02c577bdecca4cf29d3d36c6cd40d5f2bb5ce04a9945c308014d6a',
}
REFERENCE = {
    TCP:'dac09b28027706436ed2cbf34d66d4ecdd3e8dcd686920e538da50c21b914153',
    DRIVER:'bb64d0aabb9dc147519f5272438950c386a6c66f6dc1f1441e392a1209e89399',
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_one(w, build, tree, source, relative, f25, donor=None):
    """Reuse Kbuild compiler and include search, redirect all outputs."""
    obj = relative.with_suffix('.o')
    target = donor.with_suffix(".o") if donor else obj
    cmd = build / target.with_name("."+target.name+".cmd")
    args = shlex.split(cmd.read_text().splitlines()[0].split(' := ', 1)[1])
    require(args[0].endswith('arm-linux-gcc') and
            args[-4:] == ['-c','-o',str(target), str(tree/(donor or relative))], 'saved compile command')
    if donor:
        args = [x.replace(str(donor.parent),str(relative.parent)).replace(donor.stem,relative.stem) for x in args]
    flags = [x for x in args[1:-4] if not x.startswith('-Wp,-MMD,')]
    require(len(flags)+6 == len(args) and '-o' not in flags and '-MF' not in flags,
            'object command outputs')
    src = w/'variant'/relative
    src.parent.mkdir(parents=True,exist_ok=True)
    (w/obj).parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,src)
    extra = [f'-fmacro-prefix-map={w}/variant/=', '-fstack-usage', '-Werror']
    if relative == DRIVER:
        extra += ['-DCONFIG_MV643XX_ETH_T0=1']
    if f25:
        extra += ['-DCONFIG_MV643XX_ETH_F25=1']
    env = dict(PATH=os.environ['PATH'],LC_ALL='C',TMPDIR=str(w))
    sp.run([args[0],*extra,*flags,'-c','-o',w/obj,src],cwd=build,env=env,check=True)
    return dict(source_sha256=sha(src), object_sha256=sha(w/obj),
                object_B=(w/obj).stat().st_size)


def stock(w, build, tree, t0):
    require(sha(build/TCP.with_suffix('.o')) == REFERENCE[TCP], 'saved TCP')
    result = {}
    for rel,src in [(TCP,tree/TCP),(DRIVER,t0)]:
        require(sha(src) == SOURCE[rel], 'stock source')
        info = compile_one(w,build,tree,src,rel,False)
        require(info['object_sha256'] == REFERENCE[rel], 'rebuilt '+rel.name)
        result[rel.name] = info
    return result


if __name__ == '__main__':
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
        result = stock(Path(temp),Path(os.environ['BUILD']),Path(os.environ['TREE']),
                       Path(os.environ['H3']).with_name('T0.c'))
        print(json.dumps(result,sort_keys=True,indent=2))
