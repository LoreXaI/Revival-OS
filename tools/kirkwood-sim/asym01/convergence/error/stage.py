"""Generate one isolated ARM926 fixture from the existing RX-ALIGN launcher."""
from pathlib import Path
import hashlib,sys,os
from shutil import copyfile
import subprocess
HERE=Path(__file__).resolve().parent
src=Path(sys.argv[1]).resolve()
dest=Path(sys.argv[2]).resolve()
assert sys.flags.dont_write_bytecode
assert hashlib.sha256((src/'stage.py').read_bytes()).hexdigest()=='8a98159095bb1217539ce5df4d7ce22d1210da251a8b1dce895fedb774e50a98'
sys.path.insert(0,str(src))
import stage as old
oldfile=old.render('same')
assert hashlib.sha256(oldfile.encode()).hexdigest()=='ef0900a81694230702819f81fe342e82cb29cd34926ec924f7c3929900503935'
assert hashlib.sha256((old.RAM/'guest.py').read_bytes()).hexdigest()=='2f8cdd1fe10ccb1b145d27b8c857cf213ed9b64dbc9cc3b88f1712e50099a39b'
dest.mkdir(mode=0o700)
copyfile(old.RAM/'guest.py',dest/'guest.py')
variant=sys.argv[3]
assert variant in ("cases","low","observe")
body=(HERE/("low.in" if variant=="low" else "cases.in")).read_text()
if variant=="observe":
    body=body.replace('    rpc.nfsd 0','    sync\n    local_case snapS\n    rpc.nfsd 0')
(dest/'services.sh').write_text(oldfile.split('for b in 0 0 0; do')[0]+body+oldfile[oldfile.index('\nrestore_n\n'):])
probe=(src/'probe.c').read_text()
assert hashlib.sha256(probe.encode()).hexdigest()=='1e88a4f682d9aafaa0a952c6bd529fef081450819621973ff3ab9c367b67e007'
extra=(HERE/'ops.h').read_text()
probe=probe.replace('int main(',extra+'\nint main(').replace('    int p=open','    if(argc==3 && !strcmp(argv[1],"case")) return op(argv[2]);\n    int p=open')
(dest/'probe.c').write_text(probe)
subprocess.run(['sh','-n',dest/'services.sh'],check=True)
