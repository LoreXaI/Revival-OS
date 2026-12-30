"""Private, synthetic QEMU guest only. Run once per new directory."""
import os,sys,shutil,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here/'md'))
import runpy
boot=runpy.run_path(str(here/'md'/'guest.py'))['boot']
os.umask(0o077)
lab,v,p1,dest,seed,extra=(Path(x).resolve() for x in sys.argv[1:7])
case=sys.argv[7]
if case not in ('sb0','sb1','clean','rw','sysro','busy','kill','resume','silent','idle'): raise ValueError(case)
with tempfile.TemporaryDirectory() as work:
    k=Path(work)/'tools'
    shutil.copytree(extra,k)
    (k/'scenario').write_text(case+'\n')
    if case=='rw': (k/'write').touch()
    if case.startswith('sb'): (k/'fault-case').write_text(case)
    boot(lab,v,p1,dest,here/'job.sh',seed,k,case if case.startswith('sb') else None)
