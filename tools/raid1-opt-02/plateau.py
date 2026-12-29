#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reduce one isolated 96 check, with or without a temporary maximum.

The controller owns acquisition and restoration. Only sealed, released
windows are eligible. Timing and the logical dose follow OPT-01 (USER_HZ 100).
MemAvailable is a proxy, not a measurement of pool ownership or PSI. Worker
ticks are subsets of the CPU budget. IRQ counts are shared, never per disk.
"""
import argparse
import opening
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
FREEZE = 'ff449823faf98d4dbe428ea6e1d594f4eb3c4ec3411d7ab73e28f8b396a027cd'
TAGS = ('REF', 'C4', 'LDMIA', 'LDMIA-R', 'LDMIA-U', 'LDMIA-R-U', 'C4-R')
CAPS = (16384, 32768)
NATIVE = (0, 'max', '1000 (system)', '200000 (system)')
RAID_NOTES = {
    'REF': 'adc0974d95db17f59903122c0f5aed2d2328762b9f1d8af08cfe4dbe2bd6fb82',
    'C4': '44063455cf0826169b2ba78b04a93de934db341f0cbb5c07aed2d02ce0a2dd7c',
    'LDMIA': 'a004b288526740b05d8a5356d7f2561b0d8f85a412f7156ccb34ddc7636bd3bc',
    'U': '6cbc134af8dbddfa50e0f93d826de271336d80b4566bed4c97a055c8a6916566',
}
MD_REF = 'e2596268d2cb9911c125c72182c0b9fe8adc410ea15e6b3b598b8712a3b33fc7'
MD_R = '8bed48ef0539e67191e0c97c39f01d51a9a096d2b76f7a045317fca771adf2d3'


def load_solo():
    """Load OPT-01 siblings without shadowing another campaign's imports."""
    names = ('mixed', 'custody', 'solo')
    saved = {k: sys.modules[k] for k in names if k in sys.modules}
    try:
        for name in names:
            path = HERE.parent / 'raid1-opt-01' / (name + '.py')
            spec = spec_from_file_location(name, path)
            module = sys.modules[name] = module_from_spec(spec)
            spec.loader.exec_module(module)
        return module
    finally:
        for name in names:
            sys.modules.pop(name, None)
        sys.modules.update(saved)


solo = load_solo()
need = solo.need


def validate_discards(plan, variant, codes):
    """52 is a discarded read only inside the reviewed active sampler."""
    need(len(codes) == 13 and all(type(x) is int for x in codes), 'discard layout')
    if 'opening_publication_recovery' not in plan:
        need(all(x in (0, 74, 114) for x in codes), 'replaced proof')
        return
    need(variant == 'LDMIA-U' and plan['opening_publication_recovery'] == opening.POLICY
         and plan.get('source_sha256', {}).get('opening-passive96.py') == opening.SAMPLER_PIN,
         'unknown opening policy')
    active = codes[2:11]
    need(all(x in (0, 74, 114) for x in codes[:2] + codes[11:]), 'idle proof')
    need(active[0] != 52 and all(x in (0, 52, 74, 114) for x in active)
         and sum(x != 0 for x in active) <= 1, 'active proof')


def limits(frame):
    return tuple(frame[k] for k in ('sync_min', 'sync_max', 'sync_speed_min', 'sync_speed_max'))


def validate_limits(before, active, after, cap_kib_s):
    need(cap_kib_s is None or (type(cap_kib_s) is int and cap_kib_s in CAPS), 'unsupported cap')
    expected = NATIVE if cap_kib_s is None else (*NATIVE[:3], f'{cap_kib_s} (local)')
    need(all(limits(f) == NATIVE for f in before + after), 'initial or restored system limits')
    need(all(limits(f) == expected for f in active), 'active limits')


def module_notes(plan, tag):
    algo, *extras = tag.split('-')
    notes = plan.get('live_notes', {})
    raid = notes.get('raid1', plan.get('live_note'))
    md = notes.get('md_mod', notes.get('md-mod', plan.get('live_md_note')))
    need(raid == RAID_NOTES['U' if 'U' in extras else algo], 'raid1 identity')
    if tag != 'REF' or md is not None:
        need(md == (MD_R if 'R' in extras else MD_REF), 'md-mod identity')
    return dict(raid1=raid, md_mod=md)


def worker_ticks(rows):
    """Report only workers whose name, PID and start tick persist in all snapshots."""
    out = {}
    for name in ('md0_raid1', 'md0_resync'):
        samples = [[p for p in f.get('processes', []) if p['comm'] == name] for f in rows]
        out[name] = None
        if not all(len(s) == 1 for s in samples):
            continue
        tasks = [s[0] for s in samples]
        if len({(p['pid'], p['start']) for p in tasks}) != 1:
            continue
        delta = {}
        for k in ('user', 'system'):
            vals = [p[k] for p in tasks]
            need(vals == sorted(vals), 'worker tick reversal')
            delta[k] = vals[-1] - vals[0]
        out[name] = delta
    return out


def enrich(result, rows):
    a, b = rows[0], rows[-1]
    result['storage_irq_s'] = result['irq']['storage'] / result['span_s']
    result['worker_ticks'] = worker_ticks(rows)
    for member, x, y in zip(result['members'], a['members'], b['members'], strict=True):
        stat = solo.diff(x['stat'], y['stat'])
        # stat[8] is instantaneous in-flight, not a monotone counter.
        need(len(stat) >= 11 and min(stat[:8] + stat[9:]) >= 0, 'member counter reversal')
        member.update(read_ms=stat[3], mean_read_ms=stat[3]/stat[0], weighted_ms=stat[10],
                      in_flight=[x['stat'][8], y['stat'][8]],
                      flushes=stat[15] if len(stat) >= 17 else None,
                      flush_ms=stat[16] if len(stat) >= 17 else None)
    need(min(result['irq'].values()) >= 0, 'IRQ reversal')


def reduce_frames(rows):
    out = solo.reduce_frames(rows)
    need(all(0 <= f['done_kib'] <= f['total_kib'] for f in rows), 'position')
    enrich(out['total'], rows)
    for part, half in zip(out['halves'], (rows[:5], rows[4:]), strict=True):
        enrich(part, half)
    for i, part in enumerate(out['intervals']):
        enrich(part, rows[i:i+2])
    out['kernel_sync_speed_KiB_s'] = [f.get('sync_speed') for f in rows]
    return out


def memory(before, active, after):
    edges = [f.get('mem_available_kib') for f in before + active + after]
    need(all(v is None or (type(v) is int and v >= 0) for v in edges), 'MemAvailable')
    pre, post = edges[len(before)-1], edges[-1]
    values = edges[len(before):len(before)+len(active)]
    return dict(before=edges[:len(before)], active=values, after=edges[-len(after):],
                active_min=min(values) if None not in values else None,
                post_minus_pre=post-pre if post is not None and pre is not None else None)


def summary(root, pin, tag, cap_kib_s=None):
    root = Path(root)
    need(tag in TAGS, 'unknown variant')
    count = solo.verify(root, pin)

    def read(name):
        return json.loads((root/(name+'.json')).read_bytes())

    gate = read('gate')
    plan = gate['plan']
    historical = plan.get('campaign') != 'RAID1-OPT-02'
    if historical:
        need(tag in ('REF', 'C4', 'LDMIA') and cap_kib_s is None, 'historical profile')
        # All original guards, including the fixed REF archive and OPT-01 freeze.
        solo.summary(root, pin, tag)
        notes = dict(raid1=plan.get('live_note'), md_mod=None)
    else:
        need(gate['id'] == root.name and all(gate[k] is True for k in (
            'authorizes_load', 'authorization', 'bench_stop_confirmed')) and
            plan['samples'] == [2, 9, 2] and plan['concurrent_client'] is False and
            plan['limits_change'] is (cap_kib_s is not None) and
            plan.get('cap_kib_s') == cap_kib_s, 'profile or cap')
        need(plan['variant'] == tag and gate['a_freeze_sha256'] == FREEZE and
             plan['campaign_plan_sha256'] == FREEZE and
             sha256((HERE/'PLAN.md').read_bytes()).hexdigest() == FREEZE, 'frozen variant')
        notes = module_notes(plan, tag)
    ctrl, result = read('controller'), read('result')
    need(result.get('remote_cleanup_verified') and result.get('timing_eligible') and
         result['state'] == 'released' and ctrl['verified'] and ctrl['final'] == 'cancelled_verified'
         and ctrl['status'] == 0 and not ctrl['issues'] and ctrl['stop_reasons'] == ['STOP'], 'custody')
    before, after = solo.idle(root, 'before'), solo.idle(root, 'after')
    active = list(map(json.loads, (root/'check.jsonl').read_bytes().splitlines()))
    chain = before + active + after
    validate_limits(before, active, after, cap_kib_s)

    def signature(f):
        return f['array_diskseq'], [(m['name'], m['diskseq']) for m in f['members']]

    need(all(f['boot_sha256'] == plan['identity'] and signature(f) == signature(chain[0])
             for f in chain), 'boot or device changed')
    need(all(f['uptime'] <= f['uptime_end'] for f in chain) and
         all(a['uptime_end'] < b['uptime'] for a, b in zip(chain, chain[1:])), 'ordering')
    out = reduce_frames(active)
    for k, j in [('rate_MiB_s', 'mdstat_MiB_s'), ('cpu_ms_MiB', 'global_busy_ms_per_check_MiB')]:
        need(abs(out['total'][k] - ctrl['measurement'][j]) < 1e-8, 'monitor agreement')

    def edge(f):
        return dict(md=f['array_stat'][6], members=[m['stat'][6] for m in f['members']],
                    celsius=[m['temperature_c'] for m in f['members']])

    elapsed = solo.timeline(root)
    armed = int((root/'events').read_bytes().splitlines()[0].split()[1])
    need(before[-1]['uptime_end']*1000 <= armed and
         armed+elapsed['READY'] <= active[0]['uptime']*1000 and
         active[-1]['uptime_end']*1000 <= armed+elapsed['STOP'] and
         armed+elapsed['FINAL'] <= after[0]['uptime']*1000, 'phase boundaries')
    out.update(variant=tag, historical=historical, parent_sha256=pin, files=count,
               elapsed_ms=elapsed, live_note_sha256=notes, idle=[solo.segment(*before), solo.segment(*after)],
               writes_sectors_and_thermal=[edge(f) for f in (before[-1], active[0], active[-1], after[0])],
               volume_KiB=active[0]['total_kib'], limits=list(limits(active[0])),
               mem_available_KiB=memory(before, active, after), cap_KiB_s=cap_kib_s,
               deviation_from_cap_pct=(100*(1024*out['total']['rate_MiB_s']/cap_kib_s - 1)
                                       if cap_kib_s else None))
    if not historical or 'clean_republication_limit_per_passive_snapshot' in plan:
        need(plan['clean_republication_limit_per_passive_snapshot'] == 1, 'reader version')
        repeats = [f['discarded_passive_rc'] for f in chain]
        validate_discards(plan, tag, repeats)
        out['passive_discard_codes'] = repeats
        out['custody_discards'] = (root/'hooks.log').read_text().count('passive-discarded ')
    return out


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive', type=Path)
    cli.add_argument('sha256')
    cli.add_argument('variant', choices=TAGS)
    cli.add_argument('--cap-kib-s', type=int, choices=CAPS)
    args = cli.parse_args()
    print(json.dumps(summary(args.archive, args.sha256, args.variant, args.cap_kib_s),
                     indent=2, sort_keys=True, allow_nan=False))
