# SPDX-License-Identifier: GPL-3.0-or-later
"""Host wall/user+system illustrative only. Never executes live service paths."""
from pathlib import Path
from statistics import median
import json,re,resource,subprocess,time
from tempfile import TemporaryDirectory
from qualify import HERE, ADDR, fixture, program

def measure():
    with TemporaryDirectory(dir=HERE) as tmp:
        f=Path(tmp)
        fixture(f,'s1')
        baseline=program()
        candidate='set -eu\naddress_hex="$1"\nsmb_listening() { '+str(HERE/'discovery-smb-listening.host.fixture')+' "$address_hex"; }\nsmb_listening\nexit $?\n'
        profiles={}
        for name,script in [('reference',baseline),('prototype',candidate)]:
            (f/name).write_text(script)
            cmd=['busybox','sh',name,ADDR]
            res=subprocess.run(['strace','-qq','-f','-e','trace=process']+cmd,cwd=f,capture_output=True,env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},timeout=5,check=True)
            forks=re.findall(rb'\b(?:clone|fork|vfork|clone3)\(.*?\)\s+=\s+[1-9]\d*',res.stderr)
            assert len(forks)==(22 if name=='reference' else 1),(name,len(forks))
            profiles[name]=dict(task_children=len(forks),wall_us=[],cpu_us=[])
        def run(name,record=True):
            cmd=['busybox','sh',name,ADDR]
            u=resource.getrusage(resource.RUSAGE_CHILDREN)
            t=time.monotonic_ns()
            subprocess.run(cmd,cwd=f,capture_output=True,env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},timeout=5,check=True)
            w=time.monotonic_ns()-t
            v=resource.getrusage(resource.RUSAGE_CHILDREN)
            if record:
                profiles[name]['wall_us'].append(round(w/1000))
                profiles[name]['cpu_us'].append(round((v.ru_utime+v.ru_stime-u.ru_utime-u.ru_stime)*1e6))
        for name in profiles:run(name,False)
        for _ in range(6):
            for name in ('reference','prototype','prototype','reference'):run(name)
        for result in profiles.values():
            for metric in ('wall_us','cpu_us'):
                result[metric+'_median']=median(result[metric])
        return profiles

if __name__=='__main__':print(json.dumps(measure(),sort_keys=True,indent=2))
