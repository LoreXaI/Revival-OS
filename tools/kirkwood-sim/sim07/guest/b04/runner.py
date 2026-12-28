"""One B04 session. Apply only the source mount and its witnesses over B03."""
import hashlib
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parents[1] / 'b03' / 'runner.py'
PIN = 'e2c67f44b3ca3af4b4b9f1fe7a73c221704543b99a4110c716673b9b9b912128'
if not __debug__ or hashlib.sha256(BASE.read_bytes()).hexdigest() != PIN:
    raise ValueError('B03 adapter mismatch or assertions disabled')

previous = runpy.run_path(str(BASE))
original = previous['compose']

SETUP = r"""
    probe='/srv/revival/data/probe'
    def ram(stage):
        line=vm.sh('echo RAMWITNESS && stat -c "%u:%g:%a:%d" '+probe+' /srv/revival/data && '
                   "awk '$2==\"/srv/revival/data/probe\" || $2==\"/srv/revival/data\" {print $2,$3,$4}' /proc/mounts && "
                   "grep -E '^(MemAvailable|SwapTotal|SwapFree|Shmem):' /proc/meminfo && "
                   'if test -f '+probe+'/testdata; then stat -c "FILE %d %s %a" '+probe+'/testdata; fi')
        rows=line.rsplit('RAMWITNESS\n',1)[-1].splitlines()
        uid,gid,mode,dev=map(int,rows[0].split(':'))
        parent_dev=int(rows[1].split(':')[-1])
        mounts=[r.split() for r in rows if r.startswith('/srv/')]
        mem={r.split(':')[0]:int(r.split()[1]) for r in rows if ':' in r and 'kB' in r}
        files=[list(map(int,r.split()[1:])) for r in rows if r.startswith('FILE ')]
        entry=dict(stage=stage,rights=[uid,gid,mode],device=dev,parent=parent_dev,
                   mounts=mounts,memory_KiB=mem,files=files)
        with (D/'ram.jsonl').open('a') as rec:
            print(json.dumps(entry),file=rec)
        assert mem['SwapTotal']==mem['SwapFree']==0 and mem['MemAvailable']>0
        assert mode==700 and len([m for m in mounts if m[:2]==['/srv/revival/data','ext4']])==1
        if stage=='initial':
            assert dev==parent_dev and len(mounts)==1 and not files
            return entry
        assert entry['rights']==initial_ram['rights'] and parent_dev==initial_ram['parent']
        if stage=='released':
            assert dev==parent_dev and len(mounts)==1 and not files
        else:
            assert dev!=parent_dev and len(mounts)==2
            assert any(m[:2]==[probe,'tmpfs'] and 'noswap' in m[2].split(',') for m in mounts)
            if stage=='mounted':
                assert not files
            else:
                assert files==[[dev,49<<20,644]]
    initial_ram=ram('initial')
    uid,gid,_=initial_ram['rights']
    vm.sh(f'mount -t tmpfs -o size=64m,noswap,mode=0700,uid={uid},gid={gid} tmpfs {probe}')
    ram('mounted')
    vm.sh("cd "+probe)
"""


def compose():
    src = original()
    for old, new in [
        ('    vm.sh("cd /srv/revival/data/probe")', SETUP),
        ('        initial=edge()', "        ram('pre-'+str(idx))\n        initial=edge()"),
        ('        final=edge()', "        final=edge()\n        ram('post-'+str(idx))"),
        ("    log('release', restored=True)", """    vm.sh('cd / && umount '+probe)
    ram('released')
    log('release', restored=True)"""),
    ]:
        if src.count(old) != 1:
            raise ValueError('B03 driver changed')
        src = src.replace(old, new)
    compile(src, 'p4-guest-b04', 'exec')
    return src


if __name__ == '__main__':
    # Keep B03's internal CSV names local to the new, distinct session.
    main = previous['main']
    main.__globals__.update(compose=compose, __file__=__file__)
    main()
