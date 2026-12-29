# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only, opt-in physical RAID1 profile. No changes to prior calibrations."""
from pathlib import Path
from math import isfinite
import hashlib
import json

EVIDENCE = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/mem04c-pcie/opt02-v2'
PIN = '40d8a85aab94c5d6f6425028b7b14ea755f45c82df85674000b82f9dc058364d'
VARIANTS = ('REF', 'LDMIA', 'LDMIA-R', 'LDMIA-R-U', 'LDMIA-U')
CONTRASTS = (('REF', 'LDMIA'), ('LDMIA', 'LDMIA-R'), ('LDMIA-R', 'LDMIA-R-U'),
             ('LDMIA', 'LDMIA-U'), ('REF', 'LDMIA-U'))
PORTS = {'0000:00:01.0': ('0x6282', 128), '0000:01:00.0': ('0x7042', 256)}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def load(path=EVIDENCE/'data.json'):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == PIN, 'data sha256')
    return json.loads(data)


def ceiling(payload=128, overhead=24):
    """Same as mem04c.pcie.Link(1,128).ceiling for this frozen boot."""
    require(type(payload) is int and 0 < payload <= 128 and payload % 4 == 0, 'payload')
    require(overhead in (20, 24, 28), 'TLP overhead')
    return 250000000 / 2**20 * payload / (payload+overhead) / 2


def stats(row):
    ticks = row['ticks']
    ms = row['span_ms']
    members = row['members']
    start, end = row['progress_KiB']
    require(len(ticks) == 8 and min(ticks) >= 0 and len(members) == 2, 'sample')
    busy = 10*(sum(ticks)-ticks[3]-ticks[4])
    dose = (end-start)/1024
    require(dose > 0 and ms > 0 and busy > 0, 'window')
    for member in members:
        require(min(member.values()) >= 0 and member['read_ops'] > 0, 'member')
    ops, merges, sectors = (sum(m[k] for m in members)
                            for k in ('read_ops', 'merged', 'read_sectors'))
    rate = dose*1000/ms
    return dict(cpu_ms_MiB=busy/dose, rate_MiB_s=rate, logical_MiB=dose,
                busy_pct=100*busy/ms, physical_MiB_s=sectors*1000/2048/ms,
                reads_MiB=ops/dose, mean_KiB=sectors/2/ops,
                reads_plus_merges_MiB=(ops+merges)/dose,
                storage_irq_MiB=row['storage_irq']/dose, queue=[m['weighted_ms']/ms for m in members])


def window(w):
    rows, total = w['series'], w['total']
    require(len(rows) == 8, 'series length')
    require(rows[0]['progress_KiB'][0] == total['progress_KiB'][0] and
            rows[-1]['progress_KiB'][1] == total['progress_KiB'][1] and
            all(a['progress_KiB'][1] == b['progress_KiB'][0]
                for a, b in zip(rows, rows[1:])), 'continuity')
    for k in ['span_ms', 'storage_irq']:
        require(sum(r[k] for r in rows) == total[k], k)
    require([sum(v) for v in zip(*(r['ticks'] for r in rows))] == total['ticks'], 'ticks')
    for i, member in enumerate(total['members']):
        for k in ['read_ops', 'merged', 'read_sectors', 'weighted_ms']:
            require(sum(r['members'][i][k] for r in rows) == member[k], k)
    series = [stats(r) for r in rows]
    ranges = {k: [min(r[k] for r in series), max(r[k] for r in series)]
              for k in ('cpu_ms_MiB', 'rate_MiB_s', 'mean_KiB')}
    return dict(total=stats(total), interval_ranges=ranges, intervals=series)


def projection(profiles, target, payload=128, overhead=24):
    """Hold only aggregate cost/MiB constant. Never infer service throughput."""
    require(isfinite(target) and 0 < target <= ceiling(payload, overhead), 'link or rate')
    cpu = {key: p['total']['cpu_ms_MiB'] * target/10 for key, p in profiles.items()}
    require(all(v <= 100 for v in cpu.values()), 'CPU')
    contrasts = {}
    for before, after in CONTRASTS:
        left, right = profiles[before], profiles[after]
        a, b = left['interval_ranges']['cpu_ms_MiB'], right['interval_ranges']['cpu_ms_MiB']
        contrasts[before+' -> '+after] = dict(
            saved_points=cpu[before]-cpu[after],
            all_interval_extremes_points=[(a[0]-b[1])*target/10,(a[1]-b[0])*target/10])
    return dict(target_MiB_s=target, cpu_pct=cpu, contrasts=contrasts)


def report(data):
    require(data['schema'] == 'opt02-2' and set(data['windows']) == set(VARIANTS), 'population')
    selected = data['windows']['LDMIA-U']
    require(selected['source'] == 'u-solo-02.json' and
            selected['parent_sha256'] == 'b81f2cbcb213583aab21dfcb0fe84e1562ddf0798bc619652e0a9f3b73690296',
            'U-02 provenance')
    for address, (device, cap) in PORTS.items():
        p = data['ports'][address]
        require((p['vendor'], p['device'], p['MPSS_B'], p['speed_code'], p['lanes'],
                 p['MPS_B'], p['MRRS_B']) == ('0x11ab', device, cap, 1, 1, 128, 512), 'link')
    profiles = {key: window(data['windows'][key]) for key in VARIANTS}
    return dict(physical=profiles, ram1_process_ms_MiB_by_pair_KiB=data['ram1_process_ms_MiB_by_pair_KiB'],
                conditional=[projection(profiles, t) for t in (8,16,24,32)],
                ceilings=[dict(payload_B=p, overhead_B=h, logical_MiB_s=ceiling(p,h))
                          for p in (64,128) for h in (20,24,28)])


if __name__ == '__main__':
    print(json.dumps(report(load()), indent=2, allow_nan=False, sort_keys=True))
