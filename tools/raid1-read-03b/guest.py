"""Extend the pinned READ-03 disposable RAID1 guest in memory."""
import sys
import os
from pathlib import Path
import tempfile
import shutil

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'raid1-read-03'
VM = """grep -E '^(nr_(free_pages|inactive_file|active_file|dirty|writeback)|workingset_refault_file|pgscan_kswapd|pgscan_direct|allocstall_[a-z]+|oom_kill) ' /proc/vmstat
    grep 'NET_[RT]X:' /proc/softirqs
    grep '^Tcp:' /proc/net/snmp"""
def once(t,a,b):
    if t.count(a)!=1:
        raise ValueError(a)
    return t.replace(a,b)

def run(kernel, dest, case):
    modes=[(0,128),(0,512),(3,128),(4,128),(5,128),(6,128)]
    script=(OLD/'guest.py').read_text()
    runner=(OLD/'run.sh').read_text()
    runner=runner.replace("    grep '^cpu ' /proc/stat","    "+VM+"\n    grep '^cpu ' /proc/stat")
    probe=(OLD/'probe.c').read_text()
    plan='long'
    local,nfs=[],[]
    def doses(items,k=270336,bs=128):
        return [f'{m} {ra} {k} {bs}' for m,ra in items]
    if case=='local':
        local=doses(modes)
        for k in (16384,16576,16960,17408):
            local+=doses([modes[i] for i in [0,4,5]],k,64)
    elif case in ('nfs','back'):
        nfs=doses(modes if case=='nfs' else modes[::-1])
    elif case in ('one','less','release'):
        plan='less' if case=='less' else 'cache'
        script=once(script,'nfs=[dose(3),dose(3)]','nfs=[dose(5),dose(6)]')
        script=once(script,"if i and plan in ('cache','less'):","if "+str(case=='release')+":")
    elif case=='stress':
        plan='severe'
    else:
        raise ValueError(case)
    if plan=='long':
        script=once(script, 'local=[dose(i) for i in [3,4]]', 'local='+repr(local))
        script=once(script, 'nfs=[dose(i) for i in [4,3]]', 'nfs='+repr(nfs))
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        tmp=Path(tmp)
        for name in ('stress.inc','stress.sh','cache.inc'):
            (tmp/name).write_text((OLD/name).read_text().replace('cmd(4,fd)','cmd(6,fd)').replace('local 4 ','local 6 '))
        (tmp/'probe.c').write_text(probe.replace('state(4,end*1024)','state(6,end*1024)'))
        (tmp/'run.sh').write_text(runner)
        ns={'__file__':str(tmp/'guest.py'),'__name__':'fixture'}
        exec(compile(script,'READ-03/guest.py','exec'),ns)
        ns['stage'](kernel,dest,plan)

if __name__=='__main__':
    os.umask(0o077)
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
