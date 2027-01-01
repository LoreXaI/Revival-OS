"""Reduce six consecutive private B receipts, no transport and no publication of disk IDs."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from arm import archived, opt, here


def require(ok, label):
    if not ok:
        raise ValueError(label)


def replay(directory):
    code = archived(opt, 'tools/opt-04/long_test.py')
    require(sha256(code).hexdigest() == 'cbb76c5698aa0929f20c39d76c7fc7cb13539f04efb0cfe06fed2bbe0f09453c', 'reducer')
    env = {'__name__': 'reducer'}
    exec(compile(code, 'long_test.py', 'exec'), env)
    paths = [directory/f'sample-{i:02}' for i in range(1,7)]
    data = env['reduce'](env['read'](p) for p in paths)
    for w in data['windows']:
        require(not any(n for d in w['host_io'] for n in d.values()), 'not quiet')
        require(not any(d[k] for d in w['counts'] for k in ('observed_wakes','smart_attempts','smart_acquisitions')), 'transition')
    rows = []
    for path, e in zip(paths, data['edges'], strict=True):
        require(e['scheduled_role']==0 and [d['refresh'] for d in e['disks']]==['maintenance','standby'], 'mixed')
        row = dict(sample=path.name, receipt=e['receipt'], thermal=None)
        rows.append(row)
        if path not in paths[3:]:
            continue
        receipt = json.loads((path/'receipt.json').read_bytes())
        raw = (path/'thermal-disk.raw').read_bytes()
        field, = [l for l in (path/'stdout').read_text().splitlines() if l.startswith('RAW thermal-disk ')]
        require(b64decode(field.split()[3],validate=True)==raw and
                sha256(raw).hexdigest()==receipt['files']['thermal-disk']['sha256'], 'thermal')
        disk = receipt['thermal']['thermal-disk']
        stamp, a, b = raw.decode('ascii').splitlines()
        require(int(stamp)==disk['uptime_s']==e['health_s'], 'different generations')
        for i, record in enumerate((a,b)):
            role, _, seq, state, temp, at, quiet = record.split()
            d = e['disks'][i]
            require(role==str(i) and seq==(path/f'power{i}.raw').read_text().split()[0] and
                    state==d['power'] and int(temp)==d['cached_c'] and
                    int(stamp)-int(at)==d['attribute_age_at_health_s'] and quiet=='-', 'disk handoff')
        require(receipt['thermal']['storage-cooling']=='absent', 'cooling')
        state = e['cooling']['thermal-state']
        require(state['level']=='full' and state['fan-write']=='submitted', 'fan')
        # Feed the actual cache and timestamp to the stock readers. Only
        # disk identity resolution is stubbed after the receipt checks above.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'revival-storage-health'
            root.mkdir()
            (root/'thermal').write_bytes(raw)
            result = sp.check_output(['busybox','sh','-ec', '''
                . "$1/fan-sensors.sh"
                . "$1/fan-policy.sh"
                fan_disk_path() { printf '/fixture/%s' "$name"; }
                fan_attribute_is() { test "$2" = "$sequence"; }
                run=$2
                if fan_cached_pair "$3"; then exit 11; fi
                fan_target medium "$4" "" "" normal
                fan_target medium "$4" 33 27 normal
                ''', 'fan', here.parents[1]/'buildroot/thermal-autonomy/stable',
                tmp, state['uptime_s'], state['mC']], text=True).splitlines()
        require(result==['full','medium'], 'fan replay')
        row.update(thermal=disk, at_publication_s=int(stamp)-int(a.split()[5]),
                   at_controller_s=int(state['uptime_s'])-int(a.split()[5]),
                   storage_cooling='absent', fan=e['cooling'], simulated_normal_pic=result)
    return dict(p1=data['p1'], rows=rows, intervals=data['windows'],
                limits='Observed at edges only. Fan replay with normal PIC and default curve, medium initially. Second target assumes new 33/27 C, not a physical sample.')


if __name__ == '__main__':
    print(json.dumps(replay(Path(sys.argv[1])),indent=2,sort_keys=True))
