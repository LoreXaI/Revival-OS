#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit the five public isolated windows, keeping U and R contrasts separate."""
from argparse import ArgumentParser
import json
from math import isclose
from pathlib import Path

from contrast import summarize, compare
from plateau import module_notes, need, NATIVE

ARMS = {'REF': 'v2/ref-solo-01', 'LDMIA': 'v3/ldmia-solo-01',
        'LDMIA-R': 'v5/r-solo-02', 'LDMIA-R-U': 'v5/ru-solo-03', 'LDMIA-U': 'v6/u-solo'}
PAIRS = [('REF', 'LDMIA'), ('REF', 'LDMIA-U'), ('LDMIA', 'LDMIA-U'),
         ('LDMIA-R', 'LDMIA-R-U'), ('LDMIA', 'LDMIA-R'), ('LDMIA-U', 'LDMIA-R-U')]


def window(arm, tag, ledger):
    need(arm['variant'] == tag and arm['historical'] is False
         and arm['cap_KiB_s'] is None and tuple(arm['limits']) == NATIVE, 'free window')
    module_notes(dict(live_notes=arm['live_note_sha256']), tag)
    row, = [e['evidence'] for e in ledger if e['evidence']['parent_sha256'] == arm['parent_sha256']]
    need(row['variant'] == tag and row['formal_timing'] is True and row['active_frames'] == 9
         and row['metric_scope'] == 'isolated_plateau' and row['native_final'] == 'cancelled_verified'
         and row['md_return'] == 'native_cancel_scope_and_two_idle_verified', 'incomplete')
    parts = arm['intervals']
    t = summarize(parts)
    need(len(parts) == 8 and t['seconds'] >= 40 and max(r['span_s'] for r in parts) <= 9, 'timing')
    for r in parts:
        ticks = r['ticks']
        need(10*(sum(ticks)-ticks[3]-ticks[4]) == r['busy_ms'], 'CPU')
    for k, v in [('cpu_ms_MiB', 'cpu_ms_MiB'), ('MiB_s', 'rate_MiB_s'), ('irq_MiB', 'storage_irq_MiB')]:
        need(isclose(t[k], arm['total'][v]), 'inconsistent totals')
    inputs = sum(m['read_ops'] + m['merged'] for r in parts for m in r['members'])
    return dict(**t, inputs_MiB=inputs/t['MiB'], post_minus_pre_KiB=arm['mem_available_KiB']['post_minus_pre'])


def report(base):
    def read(name):
        return json.loads((base/(name+'.json')).read_bytes())
    ledger = read('v6/ledger')
    data = {tag: read(path) for tag, path in ARMS.items()}
    stats = {tag: window(arm, tag, ledger) for tag, arm in data.items()}
    pairs = []
    for a, b in PAIRS:
        x, y = stats[a], stats[b]
        pairs.append(dict(pair=[a,b], speed_gain_pct=100*(y['MiB_s']/x['MiB_s']-1),
                          cpu_saved_pct=100*(1-y['cpu_ms_MiB']/x['cpu_ms_MiB']),
                          region=compare(data[a], data[b])))
    return dict(windows=stats, pairs=pairs, independent_orders=False)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('evidence', type=Path)
    print(json.dumps(report(cli.parse_args().evidence), indent=2, allow_nan=False))
