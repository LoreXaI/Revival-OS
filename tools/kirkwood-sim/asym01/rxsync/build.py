#!/usr/bin/env python3
"""Replay one Kbuild command from a trusted, prepared H3/96 build."""
import hashlib
from pathlib import Path
import shlex
import subprocess
import sys

here = Path(__file__).resolve().parent
driver, src, obj, out = [Path(p).resolve() for p in sys.argv[1:]]
rel = 'drivers/net/ethernet/marvell/mv643xx_eth'
base = driver.read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
if sha(base) != '8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a':
    sys.exit('wrong H3 source')
out.mkdir(mode=0o700)
patch = here / 'h3-rxsync.patch'
dest = out / (rel + '.c')
dest.parent.mkdir(parents=True)
apply = ['patch','-s','--fuzz=0','--batch','-o','-']
data = subprocess.check_output(apply+[str(driver),str(patch)],cwd=out)
dest.write_bytes(data)
if subprocess.check_output(apply+['-R',str(dest),str(patch)],cwd=out) != base:
    sys.exit('rollback')
cmd = (obj/rel).with_name('.mv643xx_eth.o.cmd').read_text().splitlines()[0]
flags = shlex.split(cmd.split(' := ')[1])
if flags[-4:-1] != ['-c','-o',rel+'.o'] or not flags[-1].endswith('/'+rel+'.c'):
    sys.exit('Kbuild arguments')
old = flags[-1].removesuffix('/'+rel+'.c')
args = [a.replace(old,str(src)) for a in flags[:-4] if not a.startswith('-Wp,-MMD,')]
result = out / 'mv643xx_eth.o'
subprocess.run(args+['-fmacro-prefix-map='+str(out)+'/=','-c','-o',str(result),str(dest)],cwd=obj,check=True)
tool = args[0].removesuffix('gcc')
ref = obj/(rel+'.o')
with (out/'disasm.txt').open('w') as stream:
    subprocess.run([tool+'objdump','-dr',str(result)],stdout=stream,check=True)
for k,b in [('REF',base),('RXSYNC',data),('REF.o',ref.read_bytes()),('RXSYNC.o',result.read_bytes())]:
    print(k,sha(b))
for inp in [ref,result]:
    print('size',*subprocess.check_output([tool+'size',str(inp)],text=True).splitlines()[1].split()[:3])
print('rollback PASS')
