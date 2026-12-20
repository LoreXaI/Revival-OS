#!/usr/bin/env python3
"""K5 timing of diagnostic GETs. No system cost or throughput attribution to AEAD calls."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from statistics import median

import timed
from timed import k, k5_cases as cases, preflight as probes

BATCH = 'cesa-aead-diag-01'
LAUNCHER = '3508f5b28c9279402128d73642252325224bafe340a4830d549712615ae8946b'
CAP = 120*1024
FULL, TAIL = CAP+80, probes.SIZE % CAP+80
FIELDS = ('start_ns', 'end_ns', 'thread_cpu_ns', 'message_bytes', 'iov_count', 'rc')
HASHES = {'aead-diag.py': 'a2bcca974c750daabe188da796ad0f22f4a50b080a951c15858b8c09ebb0042c',
          'aead-diag-reduce.py': '8b8e7dfa8e719b8c4033ee050633e1055953730e5857a422111fa12ce4cf2791',
          'aead-timing.arm.so': '2a2f378f84bb00bfb1729e292dae84f70a21715505a17cf5f4d24c30bdacf2f9',
          'aead-timing.c': '96f7436009032977d039348864209c2971ff888b4fc4def985c3e7b0437b2e2a',
          'counterproof.py': probes.REDUCER}


def plan():
    first = [('software', False), ('software', True), ('afalg', True), ('afalg', False)]
    return [dict(replica=replica, arm=arm, timing=on, read_cap_bytes=CAP)
            for replica, order in ((1, first), (2, reversed(first))) for arm, on in order]


def aggregate(rows):
    wall = [r['end_ns'] - r['start_ns'] for r in rows]
    cpu = [r['thread_cpu_ns'] for r in rows]
    return dict(calls=len(rows), message_bytes=sum(r['message_bytes'] for r in rows),
                iov_counts=dict(Counter(str(r['iov_count']) for r in rows)),
                thread_cpu_ns=sum(cpu), wall_ns=sum(wall), zero_cpu_calls=cpu.count(0),
                cpu_gt_wall_calls=sum(a > b for a, b in zip(cpu, wall)),
                thread_cpu_median_ns=median(cpu), wall_median_ns=median(wall),
                thread_cpu_min_ns=min(cpu), thread_cpu_max_ns=max(cpu))


def parse(raw):
    k.check(raw and raw.endswith(b'\n') and len(raw) <= 131072, 'incomplete AEAD slice')
    rows = []
    for line in raw.splitlines():
        fields = line.split(b',')
        k.check(all(x.isdigit() and len(x) <= 20 for x in fields), 'invalid AEAD fields')
        rows.append(dict(zip(FIELDS, map(int, fields), strict=True)))
    return rows


def timing(rows, evidence):
    last = 0
    data, controls = [], Counter()
    for r in rows:
        k.check(set(r) == set(FIELDS) and all(k.count(n) < 2**64 for n in r.values()), 'AEAD fields')
        k.check(0 < r['start_ns'] <= r['end_ns'] and last <= r['start_ns']
                and r['rc'] == 0 and r['iov_count'] > 0, 'AEAD chronology')
        last = r['end_ns']
        if r['message_bytes'] >= 32768:
            data.append(r)
        else:
            controls[str(r['message_bytes'])] += 1
    k.check([r['message_bytes'] for r in data] == [FULL]*(probes.SIZE//CAP) + [TAIL]
            and controls == evidence['server_control_bytes_histogram'], 'AEAD framing or controls')
    return dict(records=rows, full=aggregate(data[:-1]), residue=aggregate(data[-1:]),
                combined=aggregate(data), excluded_controls=sum(controls.values()))


def counters(first, last):
    def point(p):
        k.check(p['hz'] == 100 and len(p['ticks']) == 8, 'CPU profile')
        return dict(hz=100, uptime_ms=k.count(p['uptime_ms']), ticks=list(map(k.count, p['ticks'])))
    a, b = point(first), point(last)
    spans = [k.delta(x, y) for x, y in zip(a['ticks'], b['ticks'])]
    span = k.delta(a['uptime_ms'], b['uptime_ms'])
    k.check(span > 0, 'CPU span')
    return dict(first=a, last=b, nas_span_ms=span, nas_busy_ticks=sum(spans)-spans[3]-spans[4],
                nas_softirq_ticks=spans[6], clk_tck=100)


def diagnostic(index, info, markers, stop, ev, system, samples, wall, start, end):
    arm, replica, on = info['arm'], info['replica'], info['timing']
    if ev:
        ev = probes.evidence(arm, CAP, ev['client_message_bytes_histogram'],
                             ev['server_control_bytes_histogram'], ev['provider_actual'], ev['proof_sha256'])
        k.check(ev['provider_actual'] == ('cesa' if arm == 'afalg' else 'nettle'), 'unexpected provider')
    k.check(stop in (None, 'interrupted', 'heartbeat_expired'), 'unknown stop')
    k.check(stop or (ev and system and wall and on == (samples is not None)), 'incomplete diagnostic')
    k.check(on or samples is None, 'AEAD on disabled arm')
    probes.snapshots.validate(dict(initial=probes.snapshots.observed({}, [], {})['initial'],
                                    markers=markers, cache_after=None, before=None, after=None,
                                    status='missing_telemetry'))
    if wall is not None:
        k.check(k.count(wall) > 0, 'diagnostic wall')
    if start is not None:
        k.count(start)
    if end is None:
        k.check(stop and wall is None, 'incomplete timing')
    else:
        k.check(k.delta(start, end) == wall, 'client bounds')
    aead = timing(samples, ev) if samples is not None else None
    status = k.STOPS[stop] if stop else 'success'
    pair = 1 if arm == 'software' else 2
    w = k.window(dict(session_id='s13', run_id=f'r13-{index}', window_id='w1'),
                 dict(replica=replica, pair_id=f'p13{pair}-{replica}', read_max_bytes=CAP,
                      status=status, stop_reason=stop))
    del w['missing_reason']
    w.update(nfs_offer_Bps=0, guard_markers=markers, start_ns=start, end_ns=end,
             cesa_trial=k.reasons(dict(mode='aead_diagnostic', arm=arm, sequence=index, attempt=1,
                                       provider_evidence=ev, observer_enabled=on, aead=aead,
                                       system=system, client_wall_ns=wall), 'interrupted',
                                  aead='interrupted' if on else 'observer_disabled'))
    if ev:
        w.update(smb_bytes=probes.SIZE, smb_verified_bytes=probes.SIZE, integrity=True, censored=False,
                 nfs_bytes=0, nfs_verified_bytes=0, provider=ev['provider_actual'], read_actual_bytes=CAP)
    if system:
        busy = system['nas_busy_ticks']*10_000_000
        w.update(counter_start_ns=system['first']['uptime_ms']*10**6,
                 counter_end_ns=system['last']['uptime_ms']*10**6,
                 cpu_ns=busy if busy <= system['nas_span_ms']*10**6 else None,
                 softirq_ns=system['nas_softirq_ticks']*10_000_000)
    return k.reasons(w, 'not_measured', useful_ns='diagnostic_only', coverage_ns='diagnostic_only',
                     cpu_ns='ticks_exceed_interval' if system else 'not_measured')


def read_case(directory, index, info):
    k.check(cases.metadata(directory / 'case.json') == info, 'unexpected diagnostic')
    interrupted = (directory / 'attempt.json').exists()
    if interrupted:
        k.check(cases.metadata(directory / 'attempt.json')['status'] == 'interrupted', 'stop receipt')
    events = cases.lines(directory / 'events.jsonl')
    if interrupted and (not (directory / 'irq-guard.json').exists()
                        or not any(e['marker'] == 'watcher-closed' for e in events)):
        markers = probes.snapshots.observed({}, events, {})['markers']
        timeout = None
    else:
        markers, timeout = timed.guard_log(directory)
    stop = 'heartbeat_expired' if timeout else ('interrupted' if interrupted else None)
    if (directory / 'result.json').exists():
        result = cases.metadata(directory / 'result.json')
        ev = probes.verify_get(directory, info['arm'], CAP)
        raw = cases.metadata(directory / 'endpoints.json')
        system = counters(raw['first'], raw['last'])
        k.check(all(result[key] == value for key, value in info.items())
                and result['provider'] == ev['provider_actual']
                and all(system[key] == result[key] for key in ('nas_span_ms', 'nas_busy_ticks',
                                                              'nas_softirq_ticks', 'clk_tck')),
                'diagnostic receipt')
        path = directory / 'aead.csv'
        samples = parse(path.read_bytes()) if path.exists() else None
        if samples is not None:
            stats = timing(samples, ev)
            k.check(all(result['aead'][key] == value for key, value in stats.items() if key != 'records'),
                    'AEAD summary')
        else:
            k.check(result['aead'] is None, 'missing AEAD log')
    else:
        k.check(interrupted, 'missing result or interruption')
        ev = system = samples = None
        result = cases.metadata(directory / 'attempt.json')
        if result.get('client_end_ns') is not None:
            result['client_wall_ns'] = k.delta(result['client_start_ns'], result['client_end_ns'])
        if (directory / 'endpoints.json').exists():
            raw = cases.metadata(directory / 'endpoints.json')
            system = counters(raw['first'], raw['last'])
        if (directory / 'proof.json').exists():
            ev = probes.verify_get(directory, info['arm'], CAP)
    return diagnostic(index, info, markers, stop, ev, system, samples, result.get('client_wall_ns'),
                      result.get('client_start_ns'), result.get('client_end_ns'))


def manifest(revision, launcher, rows):
    k.check(re.fullmatch('[a-f0-9]{40}', revision) and launcher == LAUNCHER,
            'result or launcher hash')
    m = k.manifest(BATCH, k.ETH)
    m.update(dtb_sha=k.DTB, build_source='kernel_notes', guard_version=k.GUARD,
             missing_reason={}, profile=BATCH, extension='cesa-trial-1', fit_allowed=False,
             timing_eligible=False, samba_sha=revision, preflight_batch=probes.BATCH,
             preflight_manifest_sha256=sha256((timed.PROBE / 'manifest.json').read_bytes()).hexdigest(),
             clocksource='orion_clocksource', runner_sha256=HASHES['aead-diag.py'],
             reducer_sha256=HASHES['aead-diag-reduce.py'], launcher_sha256=launcher,
             observer_sha256=HASHES['aead-timing.arm.so'], observer_source_sha256=HASHES['aead-timing.c'])
    m['units'].update(cpu_ticks='CLK_TCK', uptime_ms='ms')
    m['clock'].update(aead='nas-monotonic', thread_cpu='nas-thread-cputime')
    m['inventory'] = [dict(info, sequence=i, status=rows[i-1]['status'] if i <= len(rows) else 'not_started')
                      for i, info in enumerate(plan(), 1)]
    return m


def validate(path):
    m, data = k.read(path)
    del m['file_hashes']
    rows = data['windows']
    k.check(k.encode(m) == k.encode(manifest(m['samba_sha'], m['launcher_sha256'], rows))
            and set(data) == {'windows', 'tcp'} and not data['tcp'], 'diagnostic profile')
    k.check(0 < len(rows) <= len(plan()) and all(w['status'] == 'success' for w in rows[:-1])
            and (len(rows) == len(plan()) or rows[-1]['status'] != 'success'), 'missing attempt')
    for index, row in enumerate(rows, 1):
        x = row['cesa_trial']
        system = x['system']
        if system is not None:
            system = counters(system['first'], system['last'])
        samples = x['aead']['records'] if x['aead'] is not None else None
        expected = diagnostic(index, plan()[index-1], row['guard_markers'], row['stop_reason'],
                              x['provider_evidence'], system, samples, x['client_wall_ns'],
                              row['start_ns'], row['end_ns'])
        k.check(k.encode(row) == k.encode(expected), 'unexpected diagnostic fields')
    return data


def write(path, source, revision):
    meta = cases.metadata(source / 'run.json')
    k.check(meta['proofs'] == timed.references() and k.encode(meta['plan']) == k.encode(plan())
            and all(meta['hashes'][key] == value for key, value in HASHES.items()), 'source identity')
    k.check(cases.metadata(source / 'cleanup.json')['verified'] is True, 'cleanup')
    rows = []
    for index, directory in enumerate(sorted(source.glob('case-*')), 1):
        k.check(directory.name == f'case-{index:02d}' and index <= len(plan()), 'case order')
        rows.append(read_case(directory, index, plan()[index-1]))
    m = manifest(revision, meta['hashes']['aead-diag-launch.arm'], rows)
    timed.publish(path, dict(windows=rows, tcp=[]), m, validate)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch', type=Path)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--samba-sha')
    args = parser.parse_args()
    if args.source:
        if not args.samba_sha:
            parser.error('specify --samba-sha')
        write(args.batch, args.source, args.samba_sha)
    print(args.batch.name, dict(Counter(w['status'] for w in validate(args.batch)['windows'])))
