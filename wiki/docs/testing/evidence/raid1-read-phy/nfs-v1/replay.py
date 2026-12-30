"""Recompute the NFS comparisons from the anonymised, ordered observations."""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import math
import sys

ROOT = Path(__file__).resolve().parent
MIB = 1 << 20


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def diff(x, y):
    items = [b - a for a, b in zip(x, y, strict=True)]
    require(min(items) >= 0, 'counter reset')
    return items


def cache(text):
    return {k: int(v) for k, v in (line.split(':') for line in text.splitlines()) if k != 'mean age (ms)'}


def dose(row, cap, tandem):
    size = 264 + int(tandem)
    require(row['md_KiB'] == row['md_return_KiB'] == cap, 'readback')
    require(row['verified_B'] == size * MIB and row['cold_pages'] == 0, 'payload')
    a, b, tail = row['frames']
    steps = row['step_ns']
    require(len(steps) == 264 and min(steps) > 0, 'delivery')
    span = sum(steps)
    overhead = row['edge_uncertainty_ns']
    ns = row['clock_resolution_ns']
    require(0 < ns < span / 2 and overhead >= 0, 'clocks')
    require(b['relative_ns'][1] + 10**7 == span + overhead, 'edge')
    times = sorted(steps[1:])
    v = dict(MiB_s=264 * 10**9 / span, first_ms=steps[0] / 1e6,
             process_ms_MiB=row['process_ns'] / 1e6 / 264, max_ms=max(times) / 1e6)
    for p in (50, 95, 99):
        v[f'p{p}_ms'] = times[math.ceil(p * len(times) / 100) - 1] / 1e6
    f = dict.fromkeys(v, 2 * ns / 1e6)
    f.update(MiB_s=264 * 10**9 / (span - 2 * ns) - v['MiB_s'], process_ms_MiB=2 * ns / 1e6 / 264)
    cpu = diff(a['cpu'], b['cpu'])
    require(abs(sum(cpu[:8]) * 10**7 - span) <= overhead + 2 * 10**7, 'CPU time')
    for key, ticks in [('busy', sum(cpu[i] for i in [0, 1, 2, 5, 6])), ('iowait', cpu[4]),
                       ('idle', cpu[3]), ('softirq', cpu[6])]:
        v[key + '_ms_MiB'] = ticks * 10 / 264
        f[key + '_ms_MiB'] = (20 + overhead / 1e6) / 264
    require(row['drain'] == tail['disk'], 'unstable')
    devices = {}
    for dev in ['rd0', 'rd1', 'parent0', 'parent1', 'md0']:
        start, end = a['disk'][dev], tail['disk'][dev]
        require(start[8] == end[8] == 0, 'pending')
        d = diff(start, end)
        require(not any(d[i] for i in (4, 6, 11, 15) if i < len(d)), 'writes')
        devices[dev] = d
    for i in ['0', '1']:
        require(devices['rd' + i][2] == devices['parent' + i][2], 'foreign sectors')
    reads, merges, sectors = [devices['rd0'][i] + devices['rd1'][i] for i in range(3)]
    require(devices['md0'][2] == sectors >= size * 2048 and reads > 0, 'sectors')
    extra = sectors - size * 2048
    v.update(member_reads_MiB=reads / 264, merges_MiB=merges / 264, extra_sectors=extra, md_extra_sectors=extra)
    f.update(member_reads_MiB=4 / 264, merges_MiB=4 / 264, extra_sectors=4, md_extra_sectors=2)
    n = row['nfs']
    require(b['io'] == tail['io'] and b['proc3'] == tail['proc3'], 'NFSD tail')
    io, proc = diff(a['io'], b['io']), diff(a['proc3'], b['proc3'])
    ops = n['rpc']['READ']['operations']
    fs = n['fsinfo_before']
    require(proc[19] >= fs['operations'] == fs['transmissions'] > 0, 'FSINFO')
    require(proc[6] == ops and io[1] == proc[7] == proc[21] == 0, 'server')
    require(n['bytes']['normal_read'] == size * MIB <= io[0] == n['bytes']['server_read']
            and io[0] <= ops * 262144, 'bytes')
    for rpc in n['rpc'].values():
        require(rpc['operations'] == rpc['transmissions'] and not rpc.get('errors')
                and not rpc['major_timeouts'], 'RPC')
    x, y = cache(a['filecache']), cache(b['filecache'])
    require(x['total inodes'] == x['lru entries'] == 0, 'old files')
    for key, val in n['filecache']['delta'].items():
        require(y[key] - x[key] == val >= 0, 'filecache')
    misses = ops - y['cache hits'] + x['cache hits']
    require(y['acquisitions'] - x['acquisitions'] == ops and
            1 + int(tandem) == misses <= y['allocations'] - x['allocations'], 'freshness')
    require(bool(proc[16] + proc[17]) == tandem, 'directory')
    for key, trigger in [('second', 16), ('listing', 32)]:
        require((key in row) == tandem, 'concurrency')
        if tandem:
            z = row[key]
            require(z['trigger_mib'] == trigger and z['overlap_ns'] > 0
                    and z['latency_ns'] > z['wait_ns'] >= 0, 'phase')
            v[key + '_ms'] = z['latency_ns'] / 1e6
            f[key + '_ms'] = 2 * ns / 1e6
    info = dict(reads=reads, extra_KiB=extra / 2, irq7042=b['irq7042'] - a['irq7042'],
                retrans=b['retrans'] - a['retrans'], READ=ops, server_extra_B=io[0] - size * MIB)
    return v, f, info


def replay(o):
    partial = o['profile'] == 'tandem'
    require(o['profile'] in ['single','tandem'], 'profile')
    if partial:
        require(o['origin']['baseline_only'] and o['origin']['final512'] is None, 'incomplete')
    else:
        require(o['origin']['custody_distinct'], 'profile')
    order = (128,128) if partial else (128,128,128,512,512,128)
    require(len({r['source'] for r in o['rows']}) == len(order), 'duplicates')
    ds = [dose(x, cap, o['profile'] == 'tandem') for x, cap in
          zip(o['rows'], order, strict=True)]
    a, b = ds[:2]
    floor = {k: max(a[1][k], b[1][k], abs(a[0][k] - b[0][k])) for k in a[1]}
    require(floor == o['thresholds'], 'A/A')
    if partial:
        return ds, []
    pairs = []
    for i, j in [(2, 3), (5, 4)]:
        ref, variant = ds[i], ds[j]
        item = {}
        for k, margin in floor.items():
            limit = max(margin, ref[1][k], variant[1][k])
            delta = variant[0][k] - ref[0][k]
            beyond = abs(delta) > limit and not math.isclose(abs(delta), limit, rel_tol=1e-10, abs_tol=1e-12)
            item[k] = (delta, limit, beyond)
        pairs.append(item)
    return ds, pairs


def check_negatives(o):
    def changes(t):
        r = t['rows']
        yield r[0], 'cold_pages', 1
        yield r[1], 'source', r[0]['source']
        if t['profile'] == 'tandem':
            yield r[0], 'verified_B', 0
            yield r[1], 'md_KiB', 512
            yield r[0]['second'], 'overlap_ns', 0
            yield r[1]['listing'], 'trigger_mib', 16
            yield t['thresholds'], 'second_ms', -1
            yield r[1]['nfs']['rpc']['READ'], 'operations', 0
            return
        yield r[2], 'verified_B', 0
        yield r[3], 'md_KiB', 128
        yield r[4]['nfs']['rpc']['READ'], 'operations', 0
        yield r[5]['nfs']['bytes'], 'normal_read', 0
        yield r[1]['frames'][0], 'filecache', r[1]['frames'][1]['filecache']
        yield r[0]['drain']['rd1'], 8, 1
        yield t['thresholds'], 'MiB_s', -1
    for i in range(len(list(changes(o)))):
        t = deepcopy(o)
        obj, k, v = list(changes(t))[i]
        obj[k] = v
        try:
            replay(t)
        except ValueError:
            continue
        raise AssertionError(i)
    print(i + 1, 'negative tests passed')


if __name__ == '__main__':
    for line in (ROOT / 'SHA256SUMS.txt').read_text().splitlines():
        stamp, filename = line.split()
        require(hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() == stamp, filename)
    for profile in sys.argv[1:] or ['single', 'tandem']:
        evidence = json.loads((ROOT / (profile + '.json')).read_bytes())
        ds, pairs = replay(evidence)
        print(profile)
        for values, _, facts in ds:
            print(round(values['MiB_s'], 3), facts)
        for k in pairs[0] if pairs else []:
            print(k, [(round(d[k][0], 5), round(d[k][1], 5), d[k][2]) for d in pairs])
        check_negatives(evidence)
