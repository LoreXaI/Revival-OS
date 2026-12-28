"""PHY-01. Read-only replay of one historical r3 RAID1 check, prior to MD depth 4.
--extract DIR emits a public projection of pinned private data on stdout.
--verify FILE rebuilds the summary from the anonymous input, without hardware.
"""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

PINS = {
    'phases.jsonl': 'a9b03e48df663eb47034c90fd250731b4ebd91cf01abc88c09795cbd9f17759c',
    'samples.jsonl': '2205d32d702119555fcd2921afe248e530c09e2616c274ab6ecd5de0198f8ab2',
    'status.jsonl': '1f4590c9edcbcbf6e40d0dc4cfda8217f36bbf7f4630f55449001170a3e95afd',
    'watch-result': 'ca6bd1a81bcfc91ba0fc567165fd5a0c0c3c7d23e95678039b9cba2cf5c99a49',
    'experiment.py': 'dcdba8c63c5638a93326a744c583502a234a45d3e365c2360ea4cb0717c2e74a',
    'md-sample.sh': 'd3485e2b0a90d3e4c6219057c7d4084cfa2e5a5d6921689bc31feb1a7e230f5b',
    'md-report.py': 'be90364f5761efe7e21b15b868e443fced621506c05c110c975c0215859565e5',
    'cold.c': '5bb69d6ac1c97897d3e2775939df93d84ea012fc6ec3a8a5430ecad51a034933',
    'md-watch.sh': '8edd83c2b0564877bd48e10e2f6f9446b572725417df8c071ce2453d6c6abe9a'
}
ORDER = 'ABDCEDCBEA'
CAP = dict(A=200000, B=32768, C=24576, D=16384, E=8192)
REF = dict(A=10.44, B=9.80, C=10.73, D=10.25, E=8.09)
INPUT_SHA = '107fe6cd7930906643f6b4d32b1223c3a75d551673456be070ecf804c9901000'


def check(ok, label):
    if not ok:
        raise ValueError(label)


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def project(folder):
    files = {}
    for name, pin in PINS.items():
        raw = (folder/name).read_bytes()
        check(hashlib.sha256(raw).hexdigest() == pin, name)
        if name.endswith('.jsonl'):
            files[name] = [json.loads(row) for row in raw.splitlines()]
        elif name == 'watch-result':
            check(raw.split() == [b'cancelled', b'29248384', b'0'], name)
    samples, phases = files['samples.jsonl'], files['phases.jsonl']
    status = files['status.jsonl']
    check(len(phases) == len(status) == 10 and len(samples) == 76, 'counts')
    t0 = samples[0]['uptime']
    reads = []
    seqs = set()
    for s in samples:
        members = s['members']
        seqs.add((s['array_diskseq'], *(m['diskseq'] for m in members)))
        check(len(members) == 2 and all(m['state'] == 'in_sync' and m['fresh']
                                       for m in members), 'members')
        check(s['coherent'] and s['sync_action'] == 'check' and
              s['degraded'] == s['mismatch_cnt'] == s['ext4_errors'] == 0, 'health')
        check(s['sync_speed_min'] == '1000 (system)', 'minimum')
        checkpoint, total = map(int, s['sync_completed'].split('/'))
        check(total == 2*s['total_kib'] == 3903891112, 'total')
        reads.append(dict(begin_s=round(s['uptime']-t0, 2),
                          end_s=round(s['uptime_end']-t0, 2),
                          mdstat_KiB=s['done_kib'], checkpoint_sectors=checkpoint,
                          kernel_KiB_s=s['sync_speed'], max_KiB_s=s['sync_speed_max'],
                          cpu_ticks=s['cpu'][:8], irq=s['irq']['total'],
                          softirq=s['softirq']['total'], md_sectors=s['array_stat'][2],
                          disk_sectors=[m['stat'][2] for m in members]))
    check(len(seqs) == 1 and len(set(next(iter(seqs)))) == 3, 'identity')
    rows = []
    for i, (p, st) in enumerate(zip(phases, status), 1):
        check(st == dict(event='window-start', name=p['name'], trial=i, uptime=p['uptime_start'])
              and p['trial'] == f'{i:02d}', 'trial')
        check(abs(p['uptime_end']-p['uptime_start']-65)<1e-6 and p['action_end']=='check',
              'window')
        check(not (p['errors'] or p['telemetry_errors'] or p['smb_dir_errors'])
              and p['stream_ok'] and not p['stream_late_reads'], 'service')
        rows.append(dict(code=p['name'], start_s=round(p['uptime_start']-t0, 2),
                         smb_bytes=p['smb_bytes'], nfs_bytes=p['nfs_bytes'],
                         https_ms=[round(x, 6) for x in p['telemetry_ms']],
                         directory_ms=[round(x, 6) for x in p['smb_dir_ms']]))
    return dict(samples=reads, phases=rows)


def interval(samples, start, end, code):
    r = [x for x in samples if start <= x['begin_s'] and x['end_s'] <= end]
    target = f"{CAP[code]} ({'system' if code == 'A' else 'local'})"
    check(len(r)>=2 and all(s['max_KiB_s']==target for s in r), 'window cap')
    lo, hi = r[0], r[-1]
    span = round(hi['begin_s'] - lo['begin_s'], 2)
    progress = hi['mdstat_KiB'] - lo['mdstat_KiB']
    check(span > 0 and progress > 0, 'no progress')
    ticks = [b-a for a,b in zip(lo['cpu_ticks'], hi['cpu_ticks'])]
    check(min(ticks)>=0 and sum(ticks)>0, 'CPU')
    active = sum(ticks)-ticks[3]-ticks[4]
    disk = [b-a for a,b in zip(lo['disk_sectors'], hi['disk_sectors'])]
    ordinary = hi['md_sectors']-lo['md_sectors']
    # Each mirrored KiB read by a check implies 2 x 2 sectors. Other reads
    # are counted once on the virtual device. This is a consistency check only.
    error = 100*((sum(disk)-ordinary)/(4*progress)-1)
    return dict(n=len(r), span_s=span, begin_s=lo['begin_s'], last_s=hi['begin_s'],
                delta_KiB=progress, speed_MiB_s=progress/1024/span,
                kernel_median_MiB_s=median(x['kernel_KiB_s'] for x in r)/1024,
                disk_read_sectors=disk, md_read_sectors=ordinary, balance_error_pct=error,
                busy_pct=100*active/sum(ticks), softirq_pct=100*ticks[6]/sum(ticks),
                iowait_pct=100*ticks[4]/sum(ticks), irq_s=(hi['irq']-lo['irq'])/span,
                softirq_s=(hi['softirq']-lo['softirq'])/span)


def pct(ms, p):
    return sorted(ms)[(len(ms)*p+99)//100-1]


def round_tree(x):
    if isinstance(x, list):
        return [round_tree(v) for v in x]
    if isinstance(x, dict):
        return {k:round_tree(v) for k,v in x.items()}
    return round(x, 6) if isinstance(x, float) else x


def reduce_md(data):
    pin = hashlib.sha256(canonical(data)).hexdigest()
    check(pin == INPUT_SHA, 'projection '+pin)
    samples, phases = data['samples'], data['phases']
    check(''.join(p['code'] for p in phases)==ORDER, 'order')
    check(all(a['begin_s']<=a['end_s']<b['begin_s'] and a['mdstat_KiB']<=b['mdstat_KiB']
              for a,b in zip(samples,samples[1:])), 'timing')
    rows, summary = [], {}
    for i,p in enumerate(phases, 1):
        t, code = p['start_s'], p['code']
        rows.append(dict(trial=i, code=code, pre=interval(samples,t-40,t,code),
                         load=interval(samples,t,t+65,code),
                         smb_MiB_s=p['smb_bytes']/2**20/65,
                         nfs_MiB_s=p['nfs_bytes']/2**20/65,
                         https_p95_ms=pct(p['https_ms'],95), https_p99_ms=pct(p['https_ms'],99),
                         directory_p95_ms=pct(p['directory_ms'],95)))
    for code, cap in CAP.items():
        pair = [row for row in rows if row['code']==code]
        stats = {k:median(r[k] for r in pair) for k in
                 ('smb_MiB_s','nfs_MiB_s','directory_p95_ms','https_p95_ms','https_p99_ms')}
        for mode in ('pre','load'):
            for k in ('speed_MiB_s','busy_pct','kernel_median_MiB_s'):
                stats[mode+'_'+k] = median(r[mode][k] for r in pair)
        check(round(stats['load_speed_MiB_s'],2)==REF[code], 'published reference')
        summary[code] = dict(cap_KiB_s=cap, **stats)
    return dict(schema='phy01-md-r3-v1', raw_sha256=PINS, projection_sha256=pin,
                profile='1.91 r3 TS419P+ RAID1, one partial check, before MD depth4',
                source='docs/evidence/v1.91-rc1/md-check-limits.md',
                protocol=dict(wash_in_s=40, nominal_load_s=65, min_system_KiB_s=1000,
                              sample_period_target_s=15, smb_iosize=65536, smb_encrypted=True,
                              smb_fixture_MiB=384, nfs_direct_MiB_s=8, nfs_fixture_MiB=768,
                              dlna_s=65, directory_entries=100, https_period_s=3,
                              sector_bytes=512, mdstat_total_KiB=1951945556,
                              time_origin='first probe, NAS uptime', cpu='first eight /proc/stat fields',
                              end='check cancelled, no whole-array result'),
                limits=['pre is transient with background I/O', 'CPU is global',
                        'nominal client and sampled MD intervals differ', 'no fit or holdout'],
                inputs=data, trials=round_tree(rows), medians=round_tree(summary))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--extract', type=Path)
    mode.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if args.extract:
        print(json.dumps(reduce_md(project(args.extract)), indent=2, sort_keys=True, allow_nan=False))
    else:
        saved = json.loads(args.verify.read_bytes())
        check(canonical(saved)==canonical(reduce_md(saved['inputs'])), 'replay mismatch')
        print('PASS PHY-01 r3, 76 probes, 10 paired pre/load windows, 5 published medians')


if __name__ == '__main__':
    main()
