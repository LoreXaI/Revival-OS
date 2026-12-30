"""Recheck the sealed private ARM926 runs. Export no raw traces or identities."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'guest'))
from reduce import delta, group, require

KERNEL = '4b8516a9fd0d488a5e24e904acef08341be01c567954c9db40c8b806c631c104'
CONTROL = 'cfaa5c307b617c2caffc45267a87886c3719af502a3df9d9f20b0ed749caf628'
VM = ('workingset_refault_file', 'pgscan_kswapd', 'pgscan_direct',
      'pgsteal_kswapd', 'pgsteal_direct', 'allocstall_normal', 'oom_kill')
MEM = ('MemAvailable', 'MemFree', 'Dirty', 'Writeback', 'Shmem', 'SUnreclaim')


def rows(lines, label):
    return [list(map(int, x.split())) for x in group(lines, label)]


def parse(lines, name):
    order = ['23','0'] if name == 'ba' else ['0','23']
    n = 24 if name == 'stress' else 48
    for s in ('OWNER-DEATH-OK', 'FINISH rc=0', 'RAM-CLOSED',
              'VERIFIED LDMIA-U services raid1 2 1.0'):
        require(lines.count(s)==1, s)
    require(not any(x in s for s in lines for x in
                    ('Oops:', 'Kernel panic', 'WARNING: CPU:', 'BUG:', 'Out of memory:')), name)
    require(group(lines,'ARMED') == ['23','0'] + order and
            lines.count('DISARMED') == 3 and group(lines,'DONE') == order, 'owner')
    states = rows(lines, 'STATS')
    require(len(states)==3 and states[0]==[0]*5, 'counter start')
    results = []
    left = lines.index('OWNER-DEATH-OK')+1
    for j,mode in enumerate(order):
        right = lines.index('DONE '+mode, left)
        part = lines[left:right]
        left = right+1
        require(part.index('ARMED '+mode) < part.index('DISARMED'), 'owner order')
        (init,held,after), = rows(part, 'RESERVE')
        (release,), = rows(part, 'RELEASE')
        require(held == ((init-20480)*1024 if n==24 else 169*1048576), 'load')
        rounds = rows(part,'ROUND')
        require([i for i,_ in rounds]==list(range(1,n+1)), 'sequence')
        counters = delta(states[j+1], states[j])
        require(counters == ([1536*n,1024*n,512*n,0,0] if mode=='23' else [0]*5),
                'adoptions and fallbacks')
        vm = {}
        for key in VM:
            (a,), (b,), (c,) = rows(part,key)
            require(a<=b<=c, key)
            vm[key] = c-a
        require(vm['oom_kill']==0 and vm['pgscan_direct']+vm['pgscan_kswapd']>0, 'pressure')
        mem = {}
        for key in MEM:
            values = [v.split() for v in group(part,key+':')]
            require(len(values)==3 and all(unit=='kB' for _,unit in values), key)
            mem[key] = [int(x) for x,_ in values]
        require(release>=held//1024 and mem['MemAvailable'][2]>=held//1024, 'release')
        results.append(dict(mode=int(mode), rounds=n, writes_MiB=n*6, reads_other_MiB=n*8,
                            held_B=held, available_KiB=[init,after,min(v for _,v in rounds),release],
                            stats=counters, vm_delta=vm, mem_KiB=mem))
    return results


def run(root, name):
    folder = root/name/'run'
    seal = json.loads((folder/'end.json').read_bytes())
    data = {k:(folder/k).read_bytes() for k in ('console','start.json')}
    require(seal=={k:hashlib.sha256(v).hexdigest() for k,v in data.items()}, 'seal')
    meta = json.loads(data['start.json'])
    require(meta['boot']['kernel']==KERNEL and meta['kit']['control']==CONTROL and
            meta['case']==['raid1',2,'1.0'], 'identity')
    lines = [s.strip() for s in data['console'].decode(errors='replace').splitlines() if s.strip()]
    result = parse(lines, name)
    for prefix in ('ROUND 2 ', 'STATS ', 'DONE ', 'DISARMED', 'oom_kill ', 'RELEASE '):
        bad = lines.copy()
        del bad[next(i for i,s in enumerate(bad) if s.startswith(prefix))]
        try:
            parse(bad,name)
        except ValueError:
            continue
        raise ValueError('mutation accepted '+prefix)
    return dict(seal=seal, rejected_omissions=6, passes=result)


if __name__ == '__main__':
    data = dict(kernel=KERNEL, control=CONTROL, guest='ARM926 loopback 256 MiB N256',
                stats=['offered','adopted','resident','errors','noslot'],
                available=['before','after_reserve','min_end_round','after_release'],
                mem=['before_arm','after_work','after_disarm'],
                runs={k:run(Path(sys.argv[1]), k) for k in ('stress','ab','ba')})
    print(json.dumps(data,indent=2,sort_keys=True))
