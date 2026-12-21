# SPDX-License-Identifier: GPL-3.0-or-later
"""One fresh QK guest per configuration. Four nested, fixed windows after warm-up."""
from pathlib import Path
import subprocess as sp
from concurrent.futures import ThreadPoolExecutor
import os
import sys
import time

GROUPS="thermal storage lcd supervise cron web samba torrent nfs log ssh".split()
FULL=(1<<len(GROUPS))-1
CASES={"full":(FULL,36000,3),"empty":(0,36000,3),"hot":(FULL,52000,3),
       "cool":(FULL,31000,3),"faster":(FULL,36000,2),"full2":(FULL,36000,3)}
for i,g in enumerate(GROUPS):
    CASES["without-"+g]=(FULL^(1<<i),36000,3)
    CASES["only-"+g]=(1<<i,36000,3)

FILTERS={}
for name in ("storage-health","storage-events","media","storage-maintenance"):
    for prefix,mask,symbol in (("job-",16,"+"),("skip-",FULL,"-")):
        CASES[prefix+name]=(mask,36000,3)
        FILTERS[prefix+name]=symbol+name
CASES["no-sampler"]=(FULL^2,36000,3)
FILTERS["no-sampler"]="-storage-health"

def main(base,dest,jobs):
    dest.mkdir(mode=0o700)
    def run(name):
        mask,temp,shift=CASES[name]
        t=time.monotonic()
        rc=sp.call(["bash",Path(__file__).with_name("launch.sh"),base,dest/name,
                    str(mask),"300",str(temp),str(shift),FILTERS.get(name,"all")])
        print(name,rc,round(time.monotonic()-t,1),flush=True)
        return rc
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return int(any(list(pool.map(run,CASES))))

if __name__=="__main__":
    os.umask(0o077)
    sys.exit(main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),int(sys.argv[3])))
