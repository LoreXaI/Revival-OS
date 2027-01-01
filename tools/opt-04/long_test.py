"""Offline-only reduction of consecutive H3 SMART monitoring receipts. No transport."""
from hashlib import sha256
from pathlib import Path
import json
import sys

P1 = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
COUNTS = ('power_probes', 'smart_attempts', 'smart_acquisitions', 'observed_wakes')
TICKS = ('power_probe_ticks', 'smart_acquisition_ticks', 'cache_and_policy_ticks')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path):
    receipt = (path/'receipt.json').read_bytes()
    r = json.loads(receipt)
    require(r['complete'] and not r['rc'] and r['installed_p1_sha256'] == P1, 'profile')
    raw = (path/'stdout').read_bytes()
    require(sha256(raw).hexdigest() == r['stdout_sha256'], 'capture')
    lines = raw.decode('ascii').splitlines()

    def fields(key):
        row, = [line[len(key)+1:] for line in lines if line.startswith(key+' ')]
        return row.split()

    def data(name):
        require(name in {'health','status','workload','power0','power1','thermal-state','thermal-chassis'}, 'name')
        b = (path/(name+'.raw')).read_bytes()
        require(sha256(b).hexdigest() == r['files'][name]['sha256'], name)
        return b

    health = json.loads(data('health'))
    status = json.loads(data('status'))
    work = json.loads(data('workload'))
    job, = [j for j in status['jobs'] if j['job'] == 'smart-long']
    role = r['turn']['active_role']
    require(role in (0, 1) and status['status'] == job['state'] == 'running' and
            status['job'] == 'smart-long' and job['members'][role] == 'in_progress' and
            job['last_attempt'] == r['turn']['attempt'] and job['last_attempt']['result'] == 'in_progress',
            'separate transitions')
    now = float(fields('UPTIME')[0])
    stamp = health['uptime_seconds']
    require(now == r['uptime_s'] and 0 <= now-stamp <= 75 and
            0 <= now-work['uptime_s'] <= 360 and 0 <= r['files']['status']['age_s'] <= 360,
            'stale publication')
    require(fields('BOOT') == [r['boot_sha256']] and fields('MD') == ['clean','idle','0'] and
            lines[-1] == 'COMPLETE', 'boot or storage')
    disks, keys, ios = [], [], []
    for i, d in enumerate(health['disks']):
        power = data('power'+str(i)).decode().split()
        energy = d['energy']
        seq, size, state = fields(f'ROLE {i}')
        require(state == 'in_sync' and len(power) == 15 and seq == power[0] and
                power[2] == d['power_state'] and d['identity'] and power[4] == 'w'+d['identity'] and
                list(map(int, (power[13],power[14],power[9],power[11]))) == [energy[k] for k in COUNTS],
                'mixed generation or counters')
        keys.append((seq, size, d['identity']))
        temp_at = d['sampled_uptime_seconds']
        disks.append(dict(power=power[2], refresh=energy['smart_refresh'], cached_c=d['temperature_c'],
                          attribute_age_at_health_s=None if temp_at is None else stamp-temp_at,
                          power_age_at_edge_s=round(now-int(power[5]),2), counts={k:energy[k] for k in COUNTS}))
        io = list(map(int, fields(f'DISK {i}')))
        require(len(io) == 17, 'disk stat layout')
        ios.append({k:io[j] for k,j in zip(('reads','read_sectors','writes','written_sectors',
                                          'discards','flushes','busy_ms'),(0,2,4,6,11,15,9))})
    require(len(keys) == 2 and keys[0][2] != keys[1][2], 'members')
    cpu = health['cpu_usage']
    require(cpu['clock_ticks_per_second'] == 100, 'HZ')
    cooling = {}
    for label in ('thermal-state','thermal-chassis'):
        if label not in r['files']:
            continue
        tokens = data(label).decode('ascii').split()
        take = ('sensor','mC','level','fan-write','full-write','fan','fan_last','uptime_s')
        vals = dict(v.split('=',1) for v in tokens if v.partition('=')[0] in take)
        require(vals == r['thermal'][label], 'thermal receipt')
        if 'uptime_s' in vals:
            vals['age_s'] = round(now-int(vals['uptime_s']), 2)
        cooling[label] = vals
    edge = dict(cooling=cooling or None, publication_utc_s=r['files']['status']['mtime_utc_s'],
                receipt=sha256(receipt).hexdigest(), health_s=stamp, uptime_s=now,
                workload_window_s=work['window_s'], workload_age_s=round(now-work['uptime_s'],2),
                host_signal=work['signal'], cpu_pct=work['cpu_pct'], members=work['members'],
                scheduled_role=role, disks=disks, ticks={k:cpu[k] for k in TICKS},
                system_processes=int(fields('CPU processes')[0]))
    return (r['boot_sha256'], job['last_attempt']['due'], keys), edge, ios


def diff(a,b):
    delta = {k:b[k]-v for k,v in a.items()}
    require(all(v >= 0 or k == 'cache_and_policy_ticks' for k,v in delta.items()), 'counter reset')
    return delta


def reduce(samples):
    edges, windows = [], []
    for generation, edge, io in samples:
        if edges:
            last = edges[-1]
            require(key == generation and last['scheduled_role'] == edge['scheduled_role'] and
                    0 < edge['uptime_s'] - last['uptime_s'] <= 365 and
                    last['publication_utc_s'] < edge['publication_utc_s'] and last['health_s'] < edge['health_s'] and
                    last['system_processes'] <= edge['system_processes'], 'split series')
            counts = [diff(x['counts'], y['counts']) for x,y in zip(last['disks'],edge['disks'])]
            ticks = diff(last['ticks'],edge['ticks'])
            def cost(kind,count):
                n = sum(c[count] for c in counts)
                return round(10*ticks[kind]/n,3) if n else None
            windows.append(dict(elapsed_s=round(edge['uptime_s']-last['uptime_s'],2),
                                health_span_s=edge['health_s']-last['health_s'],
                                host_io=[diff(x,y) for x,y in zip(prev_io,io)], counts=counts, ticks=ticks,
                                system_births=edge['system_processes']-last['system_processes'],
                                power_cpu_ms_per_probe=cost('power_probe_ticks','power_probes'),
                                smart_cpu_ms_per_attempt=cost('smart_acquisition_ticks','smart_attempts')))
        edges.append(edge)
        key, prev_io = generation, io
    require(edges, 'no input')
    return dict(p1=P1, source='B smart-monitor', edges=edges, windows=windows,
                limits='HZ100 Health only. Separate uptime and Health edges. No scheduler cost, PID tree or continuous power trace.')


if __name__ == '__main__':
    print(json.dumps(reduce(read(Path(p)) for p in sys.argv[1:]), indent=2, sort_keys=True))
