# SPDX-License-Identifier: GPL-3.0-or-later
"""RAID1-OPT-01. Read reduced solo profiles and replay pinned SIM-08 models.

python3 -B profiles.py --sim /path/to/tools/kirkwood-sim --profiles /path/to/solo
Input names REF.json (required), C4.json and LDMIA.json (optional).
No writes, fit, invented variant, promotion, or inference about SMB latency.
"""
import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = Path(os.environ.get('RAID1_SIM', HERE.parent/'kirkwood-sim'))
DATA = HERE.parents[1]/'wiki/docs/testing/evidence/raid1-opt-01/v13'
PINS = {
    'governor.py': '1e136490736eb7220421cf45465b73bc27651d35545f0e0fd9d410aa0a32b95a',
    'measure.py': '3a4b8f4aadd8ad9b165d89080cee63a0ad00ebf2ec94270e3d4754df3dc81e86',
    'guest.py': '65b76df1524430d7925a2acd6ecb665d264ca32d4f2eef1a3f1e38a2b0162ce6',
    'release/pacing.py': '78a73287d6739bd1a3259024a958145561acb057cf593f62a58ddf4c0026cee1',
    'release/carry.py': '52be15769824a1d720c6ad6be0f44330ad56b06589c565e97a8436aa4b06af5e',
    'release/drbd.py': '576c0382e3cbcf23cfbcd0c18eee29df86065cc4f7548aa7c5af74bc1c7667a1',
}
TAGS = ('REF', 'C4', 'LDMIA')
CAPS = (8, 16, 24, 32, None)
DEPTH = 4
REF_PIN = '64b4d4ee0208acbb3140aecacf90b36c80b67763c2b0fc75573862974b0dd871'


def need(ok, what):
    if not ok:
        raise ValueError(what)


def load(sim):
    root = sim.resolve()/'sim08'
    for name, pin in PINS.items():
        need(hashlib.sha256((root/name).read_bytes()).hexdigest() == pin, name)
    for name in ('__init__.py', 'release/__init__.py'):
        need((root/name).read_bytes() == b'', name)
    sys.path.insert(0, str(root.parent))
    try:
        from sim08.release import carry, drbd, pacing
    finally:
        sys.path.pop(0)
    for name in PINS:
        mod = sys.modules['sim08.'+name[:-3].replace('/','.')]
        need(Path(mod.__file__).resolve() == root/name, name)
    return pacing, carry, drbd


def validated(x):
    dose, span = x['dose_MiB'], x['span_s']
    ticks = x['ticks']
    need(len(ticks) == 8 and all(type(t) is int and t >= 0 for t in ticks), 'CPU ticks')
    busy = sum(ticks)-ticks[3]-ticks[4]
    need(0 < dose and 0 < span and busy > 0 and
         x['progress_KiB'][1]-x['progress_KiB'][0] == 1024*dose and
         x['busy_ms'] == busy*10 and
         math.isclose(x['busy_pct'], 100*busy/sum(ticks)) and
         math.isclose(x['rate_MiB_s'], dose/span) and
         math.isclose(x['cpu_ms_MiB'], busy*10/dose), 'CPU, progress or bandwidth')
    return {k:x[k] for k in ('cpu_ms_MiB','rate_MiB_s','busy_pct','span_s',
                            'progress_KiB','dose_MiB','reads_MiB','storage_irq_MiB')}


def read(root):
    profiles = {}
    seen = set()
    for tag in TAGS:
        path = root/(tag+'.json')
        if tag != 'REF' and not path.exists():
            continue
        raw = path.read_bytes()
        src = json.loads(raw)
        pin = src['parent_sha256']
        need(src['variant']==tag and len(pin)==64 and int(pin,16)>0 and pin not in seen,
             'profile identity')
        seen.add(pin)
        need(tag!='REF' or pin==REF_PIN, 'reference parent')
        need(src['limits']==[0, 'max', '1000 (system)', '200000 (system)'] and
             src['volume_KiB']>0 and (tag=='REF' or
             src['volume_KiB']==profiles['REF']['volume_KiB']), 'array or MD limits')
        total = validated(src['total'])
        halves = list(map(validated, src['halves']))
        need(len(halves)==2 and len(src['intervals'])==8 and total['span_s']>=40 and
             max(x['span_s'] for x in src['intervals'])<=9 and abs(src['total']['balance_pct'])<=2,
             'coverage')
        for pieces in (halves,list(map(validated,src['intervals']))):
            for key in ('dose_MiB','span_s'):
                need(math.isclose(sum(row[key] for row in pieces), total[key]), 'inconsistent segments')
            need(math.isclose(sum(row['dose_MiB']*row['cpu_ms_MiB'] for row in pieces),
                              src['total']['busy_ms']), 'CPU partition')
        profiles[tag] = dict(total=total, halves=halves, parent_sha256=pin,
                             profile_sha256=hashlib.sha256(raw).hexdigest(),
                             volume_KiB=src['volume_KiB'])
    return profiles


def compare(x, ref):
    cost, base = x['cpu_ms_MiB'], ref['cpu_ms_MiB']
    return dict(cpu_saving_pct=100*(1-cost/base),
                rate_gain_pct=100*(x['rate_MiB_s']/ref['rate_MiB_s']-1),
                cost_only_ceiling_MiB_s=1000/cost,
                fixed_rate_sensitivity=[dict(rate_MiB_s=cap, global_core_points_saved=(base-cost)*cap/10,
                    within_both_observed_rates=cap<=min(x['rate_MiB_s'],ref['rate_MiB_s']))
                    for cap in CAPS if cap is not None])


def project(models, capacity, cap, depth=DEPTH):
    pacing, carry, drbd = models
    rows = {}
    for key, policy in [('native','native'),('100ms','smooth'),('carry',carry.Carry())]:
        rate, waits, same, p10, p20, p100, end = pacing.compact(
            policy, capacity=capacity, cap=cap, depth=depth)
        rows[key] = dict(rate_MiB_s=rate, waits=waits, consecutive_waits_same_issued=same,
                         done10_KiB=p10, done20_KiB=p20, done100_KiB=p100,
                         end_us=end, dose_KiB=8191*64)
    # DRBD uses a different 128 MiB model. Its own open-loop control isolates
    # feedback from the tick-driven local dispatch, not from Linux native MD.
    for key, mode in [('drbd','fixed'), ('drbd_dynamic','dynamic'), ('drbd_open_control','open')]:
        d = drbd.simulate(mode=mode, paced=True, cap=cap, members=(capacity,capacity),
                          depth=depth)['summary']
        rows[key] = dict(rate_MiB_s=d['MiB_s'], end_us=d['end_us'],
                         dose_KiB=d['logical_sectors']//2, **{k:d[k] for k in
                         ('done10_KiB','done100_KiB','feedback_samples','activations',
                          'empty','full_checks','expired_sectors')})
    return dict(limit_MiB_s=cap, capacity_MiB_s=capacity, models=rows)


def report(root=DATA, sim=SIM):
    data = read(root)
    models = load(sim)
    ref = data['REF']
    for profile in data.values():
        profile['comparison'] = compare(profile['total'],ref['total'])
        profile['half_comparisons'] = [compare(a,b) for a,b in
                                        zip(profile['halves'],ref['halves'],strict=True)]
        capacity = math.floor(profile['total']['rate_MiB_s']*1024)/1024
        profile['sensitivity'] = [project(models,capacity,cap) for cap in CAPS]
        profile['slot31_control'] = [project(models,capacity,cap,31) for cap in CAPS]
    return dict(schema='raid1-opt-01-solo-sensitivity-v2', profiles=data,
                missing=[tag for tag in TAGS if tag not in data], sim08_sha256=PINS,
                depth_scenario=DEPTH, physical_fit=False, adoption=False,
                assumptions=[
                    'Measured isolated rate floored to KiB/s as effective service, not device speed.',
                    'CPU is global busy including unrelated work. Fixed rates assume constant cost.',
                    'No additional CPU stage. Timing from ideal service, not measured IRQ or DMA.',
                    'Null cap means 200000 KiB/s. 100ms is smooth (fine denominator and 10 ticks).',
                    'Slots 4 and 31 bound the model queue. Neither models the contention test of patch 0009.',
                    'DRBD fixed and dynamic vs open, 128 MiB, equal members. Pacing uses 8191 blocks.',
                    'Four 64 KiB slots per 10 ms bound paced DRBD issue to 25 MiB/s at steady state.',
                    'No SMB latency, write contention, measured wake cost, causal fit or promotion.'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--profiles', type=Path, default=DATA)
    cli.add_argument('--sim', type=Path, default=SIM)
    args = cli.parse_args()
    print(json.dumps(report(args.profiles,args.sim),sort_keys=True,allow_nan=False,indent=2))
