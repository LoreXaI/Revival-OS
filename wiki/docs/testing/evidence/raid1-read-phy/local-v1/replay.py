"""Reproduce the two local RAID1 measurements. Input is a public extract only."""
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
members = runpy.run_path(str(HERE.parent / 'members-v1' / 'members.py'))['members']
ORDER = [128, 128, 128, 512, 1024, 1024, 512, 128]
GEOMETRY = {'local': (264, 128), 'stop16x64': (16, 64)}
PROOFS = ('admitted opened_fresh same_identity same_members cold isolated integrity '
          'readback closed restored post_verified').split()
MIB = 1 << 20


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(x):
    return sha256(json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def measure(row, cap, n, request):
    require(all(row[k] is True for k in PROOFS), 'incomplete proof')
    require(row['ra_before'] == row['ra_after'] == cap, 'readahead')
    r = row['reader']
    require(r['pre_pages'] == 0 and 0 <= r['post_pages'] <= 5 * 2**18, 'residency')
    require(r['ok'] is True and r['stage'] == 'ok' and r['op'] == 'cold'
            and r['size_B'] == 5120 * MIB and r['offset_B'] == 1024 * MIB
            and r['dose_B'] == r['bytes_B'] == n * MIB and r['request_KiB'] == request
            and r['last_rc_B'] == r['last_want_B'] == request * 1024
            and not r['eof'] and r['errno'] == r['close_rc'] == r['tail_B'] == 0
            and row['verification'] == 'replica', 'reader')
    a, e, d, z = (row[k] for k in ('pre', 'end', 'drain', 'stable'))
    t = r['step_ns']
    span = r['last_ns'] - r['start_ns']
    require(len(t) == n and min(t) > 0 and span == sum(t) and r['closed_ns'] >= r['last_ns'], 'timer')
    obs = row['observed']
    require(obs['drained_ms'] - obs['dosed_ms'] >= 999 and obs['drain_pair_saved']
            and d['disk'] == z['disk'], 'drain')
    envelope = e['end_ns'] + 10_000_000 - a['begin_ns']
    slack = row['edge_uncertainty_ns']
    require(envelope == span + slack and slack >= 0, 'clock envelope')
    io = members(a['disk'], e['disk'], d['disk'])
    counts = {}
    for key in ('rd0', 'rd1', 'parent0', 'parent1', 'md0'):
        pre, end, drained = [frame['disk'][key] for frame in (a, e, d)]
        require(len(pre) == len(end) == len(drained) == 17, 'stat layout')
        require(pre[8] == drained[8] == 0, 'in flight')
        for j in range(17):
            if j != 8:
                require(pre[j] <= end[j] <= drained[j], 'counter reset')
            if j in (4, 5, 6, 7) or j >= 11:
                require(pre[j] == drained[j], 'unrelated IO')
        counts[key] = drained[2] - pre[2]
    sectors = counts['rd0'] + counts['rd1']
    require(counts['parent0'] == counts['rd0'] and counts['parent1'] == counts['rd1']
            and counts['md0'] == sectors >= n * 2048, 'sector balance')
    rd = io['members']
    reads = sum(x['reads'] for x in rd.values())
    merges = sum(x['merged'] for x in rd.values())
    delta = [y - x for x, y in zip(a['cpu'], e['cpu'], strict=True)]
    require(row['hz'] == 100 and min(delta) >= 0 and
            abs(sum(delta[:8]) * 10**7 - span) <= slack + 20_000_000, 'CPU')
    res = row['resolution_ns']
    require(res == 1000 and r['cpu_ns'] > 0, 'resolution')
    rest = sorted(t[1:])
    m = dict(MiB_s=n * 10**9 / span, first_ms=t[0] / 1e6, process_ms_MiB=r['cpu_ns'] / 1e6 / n)
    for q in (50, 95, 99, 100):
        m['max_ms' if q == 100 else f'p{q}_ms'] = rest[math.ceil(q * len(rest) / 100) - 1] / 1e6
    f = {k: 2 * res / 1e6 for k in m}
    f.update(MiB_s=n * 10**9 / (span - 2*res) - m['MiB_s'], process_ms_MiB=2*res / 1e6 / n)
    for k, idx in [('busy', (0, 1, 2, 5, 6)), ('idle', (3,)), ('iowait', (4,)), ('softirq', (6,))]:
        m[k+'_ms_MiB'] = sum(delta[j] for j in idx) * 10 / n
        f[k+'_ms_MiB'] = (20 + slack / 1e6) / n
    extra = sectors - n * 2048
    m.update(member_reads_MiB=reads/n, merges_MiB=merges/n, extra_sectors=extra, md_extra_sectors=extra)
    f.update(member_reads_MiB=4/n, merges_MiB=4/n, extra_sectors=4, md_extra_sectors=2)
    counters = {k: e[k] - a[k] for k in ('irq7042', 'irq_kirkwood', 'retrans')}
    require(min(counters.values()) >= 0, 'counter coverage')
    return dict(cap=cap, values=m, floor=f, members=io, counters=counters, extra_KiB=extra/2,
                drain_ms=[x/1e6 for x in obs['close_to_drained_bounds_ns']],
                memory_KiB=[x['mem_available_kib'] for x in (a, e, z)])


def replay(b, meta):
    p = b['profile']
    n, req = GEOMETRY[p]
    rows = b['rows']
    require(b['order'] == ORDER and len(rows) == 8 and b['dose_B'] == n*MIB
            and b['offset_B'] == 1024*MIB, 'block')
    require(len(set(b['custody_sha256'])) == 2 and b['lot_ms'][0][1] <= b['lot_ms'][1][0], 'sessions')
    require(len(set(row['source_sha256'] for row in rows)) == 8
            and all(row['identity'] == b['identity'] for row in rows), 'source')
    require(len(meta['source']) == 2 and all(r['retired'] and r['restored']
            and r['exit_md_kib'] == 128 and r['parents'] == [128, 128] for r in meta['source']), 'return')
    results = [measure(x, cap, n, req) for x, cap in zip(rows, ORDER, strict=True)]
    a, c = results[:2]
    aa = {k: max(abs(a['values'][k] - c['values'][k]), a['floor'][k], c['floor'][k])
          for k in a['values']}
    seal = digest(dict(aa=aa, rows=rows[:2], profile=p, order=ORDER, campaign=b['campaign_sha256']))
    require(aa == meta['aa'] and seal == b['frozen_aa_sha256'] == meta['aa_sha256'], 'A/A seal')
    pairs = {}
    for cap, idx in [(512, 3), (1024, 4)]:
        comparisons = []
        for i, j in [(2, idx), (7, 9 - idx)]:
            x, y = results[i], results[j]
            require(x['cap'] == 128 and y['cap'] == cap, 'pair')
            comparisons.append({k: (y['values'][k] - x['values'][k],
                                    max(aa[k], x['floor'][k], y['floor'][k])) for k in aa})
        pairs[cap] = comparisons
    return results, pairs


def check_negatives(b, meta):
    for path, value in [(('reader', 'pre_pages'), 1), (('reader', 'bytes_B'), 8),
                        (('drain', 'disk', 'rd0', 8), 1), (('ra_after',), 0),
                        (('same_identity',), False), (('reader', 'cpu_ns'), 0),
                        (('reader', 'step_ns', 0), 0), (('end', 'irq7042'), -1),
                        (('stable', 'disk', 'rd1', 4), 1), (('source_sha256',), '0'*64)]:
        changed = deepcopy(b)
        x = changed['rows'][0]
        for k in path[:-1]:
            x = x[k]
        x[path[-1]] = value
        try:
            replay(changed, meta)
        except ValueError:
            continue
        raise AssertionError(path)


def table(sets):
    def fmt(x):
        return f'{x:.4f}' if isinstance(x, float) else str(x)
    yield '\t'.join(('profile lot pass md_KiB useful_MiB call_KiB pre_pages post_pages '
                     'rd0_reads rd0_sectors rd1_reads rd1_sectors merges irq7042 irq_kirkwood '
                     'extra_KiB md_extra_KiB late_sectors ms MiB_s first_ms p50_ms p95_ms p99_ms max_ms '
                     'global_ms_MiB process_ms_MiB softirq_ms_MiB iowait_ms_MiB idle_ms_MiB '
                     'min_sampled_MemAvailable_KiB drain_min_ms drain_max_ms retrans '
                     'AA_MiB_s AA_global_ms_MiB AA_extra_sectors integrity nfs status').split())
    for name, (block, metadata, out) in sets.items():
        aa = metadata['aa']
        for i, (row, result) in enumerate(zip(block['rows'], out, strict=True)):
            v = result['values']
            r = row['reader']
            dev = result['members']['members']
            c = result['counters']
            yield '\t'.join(map(fmt, [name, ('AA' if i < 2 else 'ascending' if i < 5 else 'descending'),
                row['observed']['arm'],result['cap'], r['bytes_B']//MIB, r['request_KiB'], r['pre_pages'],
                r['post_pages'], dev['rd0']['reads'], dev['rd0']['sectors'], dev['rd1']['reads'],
                dev['rd1']['sectors'], dev['rd0']['merged']+dev['rd1']['merged'],
                c['irq7042'], c['irq_kirkwood'], result['extra_KiB'], v['md_extra_sectors']/2,
                sum(x['late_sectors'] for x in dev.values()), sum(r['step_ns'])/1e6,
                *(v[k] for k in ('MiB_s','first_ms','p50_ms','p95_ms','p99_ms','max_ms','busy_ms_MiB',
                                  'process_ms_MiB','softirq_ms_MiB','iowait_ms_MiB','idle_ms_MiB')),
                min(result['memory_KiB']), *result['drain_ms'], c['retrans'], aa['MiB_s'], aa['busy_ms_MiB'],
                aa['extra_sectors'], row['verification'], 'NA', 'valid']))


def check_partial(report):
    require(report['status'] == 'incomplete' and report['use'] == 'descriptive', 'incomplete run')
    for row, cap in zip(report['rows'], (128, 512, 1024), strict=True):
        require(row['md_KiB'] == cap, 'partial sequence')
        dev = [row['rd0'], row['rd1']]
        require(all(d['inflight'] == [0, 0] and d['writes'] == 0 for d in dev), 'partial drain')
        require(row['rd1']['reads'] == row['rd1']['sectors'] == 0, 'member distribution')
        require(sum(d['sectors'] for d in dev) == 32768 + 2 * row['extra_KiB'], 'partial balance')
        require(row['irq7042'] == row['rd0']['reads'], 'partial observed IRQ count')


if __name__ == '__main__':
    import sys
    sets = {}
    manifest = json.loads((HERE/'manifest.json').read_bytes())
    check_partial(manifest['partial'])
    for name, metadata in manifest['series'].items():
        block = json.loads((HERE/(name+'.json')).read_bytes())
        out, compare = replay(block, metadata)
        check_negatives(block, metadata)
        sets[name] = (block, metadata, out)
        if sys.argv[1:] == ['--tsv']:
            continue
        print(name, 'KiB  rd0  rd1  IRQ7042  extra_KiB  MiB/s  CPU_ms/MiB  p99_ms')
        for row in out:
            v = row['values']
            print(row['cap'], *(r['reads'] for r in row['members']['members'].values()),
                  row['counters']['irq7042'], row['extra_KiB'], round(v['MiB_s'], 3),
                  round(v['busy_ms_MiB'], 3), round(v['p99_ms'], 3))
        for cap, pairs in compare.items():
            for metric in ('MiB_s', 'busy_ms_MiB', 'extra_sectors'):
                print(cap, metric, 'delta/margin', [tuple(round(x, 4) for x in p[metric]) for p in pairs])
            if name == 'stop16x64':
                excluded = all(p['extra_sectors'][0] > p['extra_sectors'][1] for p in pairs)
                print(cap, 'veto' if excluded else 'no paired veto')
    text = '\n'.join(table(sets)) + '\n'
    if sys.argv[1:] == ['--tsv']:
        print(text, end='')
    else:
        require(text == (HERE / 'doses.tsv').read_text(), 'table mismatch')
