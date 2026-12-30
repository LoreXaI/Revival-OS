# SPDX-License-Identifier: GPL-3.0-or-later
"""Join scheduled native supervisor checks to DIAG GE0 RX84, on the NAS clock.

No control channel. FD7 markers cover decisions, not the subsequent timer
fork. Only the OBS arm can attest scheduler overlap and descendant count.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import family
import fallback
from family import check, dispatch, events, periodic, physical, trace


def match(rx, markers):
    fallback.validate(markers)
    bounds = periodic.edges(rx)
    full = [i for i, cycle in enumerate(markers)
            if bounds[0] <= cycle['start_ns'] < cycle['stop_ns'] <= bounds[-1]]
    partial = [i for i, cycle in enumerate(markers)
               if i not in full and cycle['start_ns'] < bounds[-1] and cycle['stop_ns'] > bounds[0]]
    return dict(complete=full, partial=partial, duration_ns=[
        markers[i]['stop_ns'] - markers[i]['start_ns'] for i in full])


def observed(item, markers, timed):
    packed, rx = item['trace'], item['rx']
    header, rows = trace.unpack(physical.restore(packed))
    check(header['mode'] == 1 and header['mask'] == 704 and not header['lost'] and
          header['reason'] == 1, 'incomplete observation')
    root = packed['tasks'].get('supervise')
    if root is None:
        check(not timed['complete'], 'marker without supervisor')
        return None
    stamps = periodic.edges(rx)
    start, end = stamps[0], stamps[-1]
    receiver, switches = dispatch._identity(rows, [rx['start_mono_ns'], *stamps])
    check(root != receiver and root > 0, 'ambiguous supervisor')
    tasks, births, children, vectors = family.tree(rows, root)
    segment = [(start, receiver, 0, 0, ())]
    segment.extend(row for row in rows if start < row[0] < end)
    segment.append((end, receiver, 0, 0, ()))
    ready = [(b, c) for a, b, c in events.scheduler(segment, receiver)['away_wake_resume_ns'] if c > b]
    current = [(a, b) for a, b, pid in switches if pid in tasks and a < end and b > start]
    irq = periodic.union(vectors + [(v['start_ns'], v['end_ns']) for v in events.ticks(rows)])
    for i in timed['complete']:
        for name in ('start_ns', 'stop_ns'):
            when = markers[i][name]
            check(any(a < when < b and pid == root for a, b, pid in switches),
                  'marker outside supervisor execution')
    created = [(p, t) for p, t in births[1:] if start <= t < end]
    return dict(events=header['count'], children=len(created),
                direct=sum(p == 0 for p, _ in created),
                family=family.group(current, stamps, ready, irq))


def replay(turn):
    check(turn['complete'] is True and not turn['stderr'] and turn['restored'] is True,
          'incomplete turn')
    markers = turn['cycles']
    fallback.validate(markers)
    doses = turn['doses']
    shape = [(d['profile'], d['rx']['mode']) for d in doses]
    check(shape == [('ref', 'copy'), ('obs', 'copy'), ('ref', 'full')], 'RX84 order')
    result = []
    end = 0
    for dose in doses:
        rx = dose['rx']
        check(rx['verified'] is (rx['mode'] == 'full'), 'wrong integrity control')
        check(rx['mib'] == 256 and dose['control'] == 16 and rx['start_mono_ns'] > end, 'RX84 dose')
        end = rx['start_mono_ns'] + rx['elapsed_ns']
        stats = physical.inspect(dose)
        distribution = stats['stats'].pop('all')
        timed = match(rx, markers)
        record = dict(profile=dose['profile'], mode=rx['mode'], match=timed,
                      rx={**stats['stats'], **{k: distribution[k] for k in
                          ('n','median_ns','p95_ns','p99_ns','p999_ns','max_ns','tails')}},
                      pairs_310=len(periodic.pairs(rx)), sender=stats['sender'], nas=stats['nas'],
                      counts=stats['counts'], mac=stats['mac'])
        if dose['profile'] == 'obs':
            record.update(scheduled=observed(dose, markers, timed), residents=stats['tasks'])
        result.append(record)
    matched = all(row['match']['complete'] for row in result[:2])
    check(turn['phase_qualification'] is matched, 'cycle overlap differs from receipt')
    return dict(doses=result, phase_qualification=matched, markers=len(markers),
                attempts=sum(m['fallback'] for m in markers),
                reasons=dict(Counter(m['reason'] for m in markers)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    args = parser.parse_args()
    print(json.dumps({tag: replay(turn) for tag, turn in
                      json.loads(args.input.read_bytes()).items()}, sort_keys=True, indent=2))
