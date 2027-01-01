"""One physical H3 reference, separate homogeneous running and transition windows."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import sys
from arm import archived, opt
from evidence import require


def transition(root):
    source = archived(opt, 'tools/opt-04/long_test.py')
    require(sha256(source).hexdigest() == 'cbb76c5698aa0929f20c39d76c7fc7cb13539f04efb0cfe06fed2bbe0f09453c', 'reducer')
    env = {'__name__': 'reducer'}
    exec(compile(source,'long_test.py','exec'),env)
    active = env['reduce'](env['read'](root/f'sample-{i:02}') for i in range(1,12))
    samples = []
    for i in (11,12):
        path = root/f'sample-{i:02}'
        receipt = (path/'receipt.json').read_bytes()
        r = json.loads(receipt)
        stdout = (path/'stdout').read_bytes()
        require(r['complete'] and r['rc']==0 and r['installed_p1_sha256']==active['p1'] and
                sha256(stdout).hexdigest()==r['stdout_sha256'], 'profile')
        lines = stdout.decode('ascii').splitlines()
        def raw(name):
            field, = [l for l in lines if l.startswith('RAW '+name+' ')]
            buf = (path/(name+'.raw')).read_bytes()
            require(b64decode(field.split()[3],validate=True)==buf and
                    sha256(buf).hexdigest()==r['files'][name]['sha256'],name)
            return buf
        def fields(prefix):
            row, = [l[len(prefix)+1:] for l in lines if l.startswith(prefix+' ')]
            return row.split()
        h = json.loads(raw('health'))
        status = json.loads(raw('status'))
        job, = [j for j in status['jobs'] if j['job']=='smart-long']
        turn = r['turn']
        require(job['members']==turn['members'] and job['last_attempt']==turn['attempt'] and
                job['state']==turn['state'] and h['cpu_usage']['clock_ticks_per_second']==100,'job')
        generation = (r['boot_sha256'],turn['attempt'],[fields('ROLE '+str(j)) for j in (0,1)],
                      [d['identity'] for d in h['disks']])
        stamp,*records = raw('thermal-disk').decode().splitlines()
        require(int(stamp)==h['uptime_seconds'] and len(records)==2,'thermal')
        for n,(record,d) in enumerate(zip(records,h['disks'],strict=True)):
            role,_,seq,state,temp,at,quiet=record.split()
            require(int(role)==n and seq==generation[2][n][0] and d['power_state']==state and
                    d['temperature_c']==int(temp) and d['sampled_uptime_seconds']==int(at) and
                    quiet==r['thermal']['thermal-disk']['roles'][role]['quiet_until_s'],'sample')
        for name in ('thermal-state','thermal-chassis'):
            pairs = raw(name).decode().split()
            require(all(k+'='+v in pairs for k,v in r['thermal'][name].items()),name)
        block = [list(map(int,fields('DISK '+str(n)))) for n in (0,1)]
        if samples:
            require(previous==generation and old_block==block and
                    status['status']=='deferred' and turn['reason']=='settling' and
                    turn['members']==['passed',None] and turn['done']==1,'transition')
            delta = env['diff'](old_ticks,h['cpu_usage'])
            delta.pop('clock_ticks_per_second')
            counts = [env['diff'](a['counts'], {k:b['energy'][k] for k in env['COUNTS']})
                      for a,b in zip(active['edges'][-1]['disks'],h['disks'],strict=True)]
        previous,old_block,old_ticks = generation,block,h['cpu_usage']
        samples.append(dict(receipt=sha256(receipt).hexdigest(),uptime_s=r['uptime_s'],
                            thermal=r['thermal'],members=turn['members'],reason=turn['reason']))
    return dict(p1=active['p1'], running=active['windows'],
                receipts=[e['receipt'] for e in active['edges']], boundary=samples,
                boundary_ticks=delta,boundary_counts=counts,
                limits='H3 stock, tick 10 ms. Same block counters at last two edges. No RPM or ATA trace. No exact test duration.')


if __name__=='__main__':
    print(json.dumps(transition(Path(sys.argv[1])),indent=2,sort_keys=True))
