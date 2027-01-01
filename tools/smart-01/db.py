"""Private offline kit and keeper. Read the original pins from OPT-04."""
from arm import archived, here, opt
import os
import subprocess as sp
from pathlib import Path
import tempfile

ref='891514aea4bbe8fc1a9dfdd3db46a4860349e6163c0e491c86d6d8c4c1bd2de6'
old='bf751109fa786de2a3cd0d9a63ae887ef85ac87bc130437e458d03cdc8fc7a2e'


def setup(kit, img, build):
    build = Path(build)
    from fast import prepare
    prepare(kit)
    for name in ('twin','builtin'):
        (kit/name).write_bytes((build/name/'smartctl').read_bytes())
    sp.run([os.environ['CC'],'-O2','-Wall','-Werror','-shared','-fPIC',here/'count.c','-ldl','-o',kit/'count.so'],check=True)
    (kit/'db.sh').write_bytes((here/'db.sh').read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        for name in ('build.py','keeper.c','keeper-check.sh'):
            src=archived(opt,'tools/opt-04/ram/'+name).decode()
            src=src.replace('/usr/sbin/revival-storage-health-c','/usr/sbin/smartctl').replace(old,ref)
            src=src.replace('/run/opt-04','/run/smart-db')
            (Path(tmp)/name).write_text(src)
        dest=kit.parent/'ram'
        sp.run(['python3','-B',Path(tmp)/'build.py',os.environ['CC'],img,kit/'builtin',dest],check=True)
        (kit/'keeper').write_bytes((dest/'keeper').read_bytes())
        (kit/'keeper-test').write_bytes((Path(tmp)/'keeper-check.sh').read_bytes())
        (dest/'keeper.c').write_bytes((Path(tmp)/'keeper.c').read_bytes())
        (dest/'smartctl').write_bytes((kit/'builtin').read_bytes())
        (dest/'smartctl').chmod(0o755)
