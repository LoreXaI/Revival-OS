from pathlib import Path
import sys
import os
import runpy
HERE=Path(__file__).resolve().parent
boot=runpy.run_path(str(HERE/"guest.py"))["boot"]

if __name__=='__main__':
    os.umask(0o077)
    lab,v,p1,dest,seed,extra=(Path(x).resolve() for x in sys.argv[1:7])
    boot(lab,v,p1,dest,HERE/('meta-fault.sh' if sys.argv[7].startswith('sb') else 'fault.sh'),seed,extra,sys.argv[7])
