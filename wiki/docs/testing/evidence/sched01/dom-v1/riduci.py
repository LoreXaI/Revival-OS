# SPDX-License-Identifier: GPL-3.0-or-later
"""SCHED-01 dom-v1. Solo lettura di archivi, TSV su stdout. Python >= 3.10."""
import csv
import hashlib
import json
import sys
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda: f.read(1048576), b''):
            h.update(part)
    return h.hexdigest()


def check(condition):
    if not condition:
        raise ValueError("Archivio o schema inatteso")


def original(boot, folder, keys):
    # Decodifica autonoma delle due fotografie e dei tempi di ciascuna fase.
    check(digest(folder / 'end.json') == boot['end_sha256'])
    for key, name in [('start', 'start.json'), ('disk', 'scratch.ext4'),
                      ('audit', 'audit.log'), ('console', 'console.log')]:
        check(digest(folder / name) == boot['end'][key + '_sha256'])
    check(digest(folder.parent / 'plan.json') == boot['start']['plan_sha256'])
    text = (folder / 'console.log').read_text()
    check(text.count('M4 CLOSED') == 1 and 'M4 FAIL' not in text)
    chunks = text.split('M4 ROW ')[1:]
    check(len(chunks) == 48)
    for chunk, phase in zip(chunks, boot['phases'], strict=True):
        head, before, after, *_ = chunk.split('M4 EDGE ')
        row, step = head.splitlines()
        check(row.split() == list(map(str, [
            phase['trial'], phase['policy'], *phase['file'], phase['syncs'],
            phase['start_ns'], phase['end_ns'], phase['cpu_ns'], phase['last_io_ns']
        ])))
        check(step.split() == ['M4', 'STEP', *map(str, phase['step_ns'])])
        for raw, edge in [(before, phase['pre']), (after, phase['post'])]:
            stamp, cpu, disk, *mem = raw.splitlines()
            check(list(map(int, stamp.split())) == [edge['ns'], *edge['pages']])
            check(list(map(int, cpu.split()[1:])) == edge['cpu'])
            check(list(map(int, disk.split())) == edge['sdb'])
            fields = dict((line.split()[0][:-1], int(line.split()[1]))
                          for line in mem if line.endswith(' kB'))
            check([fields[k] for k in keys] == edge['KiB'])


def counters(first, last, name):
    return [b - a for a, b in zip(first['pre'][name], last['post'][name], strict=True)]


def busy(cpu):
    return sum(cpu[k] for k in (0, 1, 2, 5, 6, 7))


def stats(steps):
    ordered = sorted(steps)
    check(ordered[0] > 0)
    return [ordered[(p * len(steps) - 1) // 100] for p in (50, 95, 99, 100)]


def reduce_boot(order, mem, boot):
    rows = boot['phases']
    check(len(rows) == 48 and boot['final']['pages'] == [0, 0, 0])
    for trial, advice in enumerate('NSRDDRSN'):
        phases = rows[trial * 5:trial * 5 + 5]
        scan = phases[2 if order == 'early' else 1]
        check(scan['file'] == [1, 0, 128] and scan['pre']['pages'][1] == 0)
        check(scan['policy'] == advice and scan['trial'] == trial)
        disk = counters(scan, scan, 'sdb')
        cpu = counters(scan, scan, 'cpu')
        total = counters(phases[0], phases[-1], 'sdb')
        times = []
        gaps = []
        previous = phases[0]['start_ns']
        for phase in phases:
            steps = phase['step_ns']
            check(len(steps) == phase['file'][2] and min(steps) > 0)
            overhead = phase['start_ns'] - previous
            previous = phase['start_ns'] + sum(steps)
            check(overhead >= 0 and previous <= phase['end_ns'])
            times.extend(steps)
            gaps.extend([steps[0] + overhead, *steps[1:]])
        check(len(times) == 208 and disk[2] == 262144)
        yield [order, mem, trial, advice, *disk[:3], disk[6], scan['cpu_ns'],
               busy(cpu), cpu[5], cpu[6], scan['end_ns'] - scan['start_ns'],
               scan['step_ns'][0], *stats(scan['step_ns']),
               *scan['post']['pages'][:2], scan['post']['KiB'][2],
               *total[:3], sum(p['cpu_ns'] for p in phases),
               busy(counters(phases[0], phases[-1], 'cpu')),
               sum(p['end_ns'] - p['start_ns'] for p in phases),
               phases[-1]['end_ns'] - phases[0]['start_ns'],
               stats(times)[1], stats(gaps)[1]]


def phases_table(order, mem, boot):
    labels = ['freddo', 'caldo', 'scan', 'riuso', 'coda'] if order == 'early' else [
              'freddo', 'scan', 'riuso', 'caldo', 'coda']
    result = []
    for trial, mode in enumerate('NSRDDRSN'):
        phases = boot['phases'][5 * trial:5 * trial + 5]
        previous = phases[0]['start_ns']
        records = []
        events = []
        first_scan = labels.index('scan')
        for pos, (phase, label) in enumerate(zip(phases, labels, strict=True)):
            pre, post = phase['pre'], phase['post']
            gap = phase['start_ns'] - previous
            steps = phase['step_ns']
            previous = phase['start_ns'] + sum(steps)
            for i, dt in enumerate(steps):
                events.append((pos, i + 1, dt, dt if i else dt + gap))
            row = [order, mem, trial, mode, pos, label, len(steps), gap,
                   *stats(steps), steps.index(max(steps)) + 1, phase['cpu_ns'],
                   *counters(phase, phase, 'sdb')[:3], pre['KiB'][0]]
            for edge in [pre, post]:
                row.extend([*edge['pages'][:2], *edge['KiB'][1:6]])
            records.append(row)
        check(len(events) == 208)
        # Gli intervalli fra fasi entrano sempre nei quattro passi maggiori?
        transitions = [e for e in events if e[2] != e[3]]
        by_time = sorted(events, key=lambda e: e[3])
        if mode in 'NS':
            check(len(transitions) == 4 and set(transitions) == set(by_time[-4:]))
            check(by_time[-5][3] < by_time[-4][3])
        # Finestra dall'apertura di scan alla coda, senza bordo in ingresso.
        after = [e for e in events if e[0] >= first_scan]
        scan = [e[2] for e in events if e[0] == first_scan]
        for j, row in enumerate(records):
            row.extend([stats(scan[:64])[1], stats(scan[64:])[1],
                        stats([e[2] for e in after])[1],
                        stats([after[0][2], *[e[3] for e in after[1:]]])[1]]
                       if j == first_scan else [0] * 4)
        result.append((records, events))
    for trial, (records, events) in enumerate(result):
        reference = result[0 if trial < 4 else 7][1]
        for col in (2, 3):
            ranked = sorted(events, key=lambda e: e[col])
            pos, index = ranked[197][:2]
            threshold = stats([e[col] for e in reference])[1]
            for j, row in enumerate(records):
                row.extend([index if pos == j else 0,
                            sum(e[0] == j for e in ranked[197:]),
                            sum(e[0] == j and e[col] > threshold for e in events)])
        yield from records


def main(source, private=None, *, phases=False):
    check(digest(source) == '3046a701c83f8468adac5874ad67738adf0556a6a785d6651dcce01b3c16b876')
    data = json.loads(source.read_bytes())
    table = []
    for order in ('early', 'later'):
        for mem in ('96', '192'):
            boot = data['series'][order]['boots'][mem]
            if private:
                folder = private if order == 'early' else private / 'later'
                original(boot, folder / mem, data['memory_KiB'])
            rows = list(reduce_boot(order, mem, boot))
            table.extend(phases_table(order, mem, boot) if phases else rows)
    out = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    if phases:
        out.writerow(('ordine RAM_MiB indice modo posizione fase MiB bordo_ns '
                      'p50_ns p95_ns p99_ns max_ns max_MiB cpu_ns letture merge settori '
                      'totale_KiB hot0_pagine scan0_pagine libera0_KiB disponibile0_KiB '
                      'cached0_KiB attiva0_KiB inattiva0_KiB hot1_pagine scan1_pagine '
                      'libera1_KiB disponibile1_KiB cached1_KiB attiva1_KiB inattiva1_KiB '
                      'prima_meta_ns seconda_meta_ns da_scan_ns da_scan_bordi_ns '
                      'rango198_MiB ultimi11 oltre_N rango198_bordi_MiB ultimi11_bordi '
                      'oltre_N_bordi').split())
        out.writerows(table)
        return
    out.writerow(('ordine RAM_MiB indice modo letture merge settori scritti_settori '
                  'cpu_ns busy_tick irq_tick softirq_tick tempo_ns primo_ns p50_ns '
                  'p95_ns p99_ns max_ns hot_pagine scan_pagine disponibile_KiB '
                  'tot_letture tot_merge tot_settori tot_cpu_ns tot_busy_tick '
                  'tot_fasi_ns tot_tempo_ns tot_p95_ns tot_p95_bordi_ns').split())
    out.writerows(table)


if __name__ == '__main__':
    phases = sys.argv[1:2] == ['--fasi']
    main(*map(Path, sys.argv[2 if phases else 1:]), phases=phases)
