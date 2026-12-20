#!/usr/bin/env python3
"""Offline K5 reduction for scheduled GETs. The NFS offer is fixed, its byte count is observed."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re

import timed
from timed import k, k5_cases as cases

CAP, SIZE, DELAY = 120*1024, 16*k.MIB, k.NS//4
RUNS = {12: 'cesa-matched-01'}
RUNNERS = {12: '44cbe4802c9ebb608999417b5ed33da7257fdc1faa08df00eb1fbddaa68d5758'}
METRICS = ('sent_ns', 'flushed_ns', 'lateness_ns', 'pull_begin_ns', 'pull_end_ns',
           'first_submit_ns', 'first_recv_ns', 'first_sink_ns', 'last_sink_ns',
           'get_duration_ns', 'max_active_sink_gap_us', 'peak_outstanding_bytes',
           'credit_blocked_checks', 'verified_ns', 'local_bytes')


def schedule(pilot=False, reduced=False):
    offsets = [2, 32] if reduced else [2, 22, 42]
    return [dict(replica=pair, provider=arm, cap=CAP, offer=8, seconds=60,
                 get_offsets_s=offsets, get_bytes=SIZE, planned_bytes=SIZE*len(offsets),
                 max_dispatch_delay_ns=DELAY, load='scheduled-whole-get')
            for pair in ([1] if pilot else [1, 2, 3])
            for arm in (('software', 'afalg') if pair % 2 else ('afalg', 'software'))]


def point(raw):
    if not raw:
        return None
    keys = ('user', 'system', 'minflt', 'majflt', 'uptime_ns', 'uptime_end_ns', 'send_ns', 'reply_ns', 'clk_tck')
    x = {name: k.count(raw[name]) for name in keys}
    k.check(x['clk_tck'] == 100 and x['send_ns'] <= x['reply_ns']
            and x['uptime_ns'] <= x['uptime_end_ns'], 'worker sample')
    x['rss_kib'] = k.count(raw['rss_kib']) if raw.get('rss_kib') is not None else None
    return k.reasons(x, 'not_observed')


def worker(a, b, row):
    ns = minor = major = None
    if a and b:
        k.check(a['reply_ns'] <= row['start_ns'] < row['start_ns'] + 60*k.NS <= b['send_ns']
                and a['uptime_end_ns'] < b['uptime_ns'], 'worker brackets do not enclose GETs')
        ns = sum(k.delta(a[name], b[name]) for name in ('user', 'system')) * 10_000_000
        k.check(ns > 0, 'worker CPU')
        minor, major = (k.delta(a[name], b[name]) for name in ('minflt', 'majflt'))
    return k.reasons(dict(first=a, last=b, same_tree_worker=True if ns else None,
                          scope='own_ticks_including_waits_between_gets', worker_cpu_ns=ns,
                          minor_faults=minor, major_faults=major,
                          guaranteed_application_ns=row['useful_ns'] if ns else None),
                     'missing_endpoints')


def read_worker(phase, receipt, row):
    a, b = phase.get('worker_before'), phase.get('worker_after')
    if a and b:
        k.check(all(a[key] == b[key] for key in ('master', 'pid', 'start')), 'worker continuity')
    result = worker(point(a), point(b), row)
    if a and b:
        k.check(all(phase['worker'][name] == result[name] for name in ('worker_cpu_ns', 'minor_faults', 'major_faults'))
                and phase['worker']['first_rss_kib'] == result['first']['rss_kib']
                and phase['worker']['last_rss_kib'] == result['last']['rss_kib']
                and receipt['worker'] == phase['worker'] and receipt['validated_tree_before_and_after']
                and phase['worker']['same_tree_worker'], 'worker receipt')
    return result


def action(raw, index, planned, deadline):
    decision = raw['decision']
    k.check(raw['slot'] == index and raw['planned_ns'] == planned
            and decision in ('submit', 'prior_get_overrun', 'dispatch_late', 'unfinished'), 'GET slot')
    fields = {name: raw.get(name) for name in METRICS}
    for n in fields.values():
        if n is not None:
            k.count(n)
    if decision == 'submit':
        k.check(None not in fields.values() and raw['local_bytes'] == SIZE and raw['digest_match'] is True
                and raw['read_lengths'] == {str(CAP): SIZE//CAP, str(SIZE % CAP): 1}, 'GET geometry')
        k.check(planned <= raw['sent_ns'] <= raw['flushed_ns'] and raw['sent_ns'] <= raw['pull_begin_ns']
                <= raw['first_submit_ns'] <= raw['first_recv_ns'] <= raw['first_sink_ns']
                <= raw['last_sink_ns'] <= raw['pull_end_ns'] <= min(deadline, raw['verified_ns'])
                and raw['lateness_ns'] == raw['sent_ns'] - planned
                and raw['get_duration_ns'] == raw['pull_end_ns'] - raw['sent_ns'], 'GET timeline')
    else:
        k.check(all(value is None for name, value in fields.items()
                    if decision != 'unfinished' or name not in METRICS[:3]), 'unobserved GET')
    done = decision == 'submit'
    return k.reasons(dict(slot=index, planned_ns=planned, decision=decision, **fields,
                          digest_match=True if done else None,
                          read_lengths=raw['read_lengths'] if done else None),
                     'unfinished' if decision == 'unfinished' else 'not_submitted')


def read_actions(directory):
    received = k.unique((r['slot'], r) for r in cases.lines(directory / 'schedule.jsonl'))
    issued = k.unique((r['slot'], r) for r in cases.lines(directory / 'dispatch.jsonl'))
    for i, raw in issued.items():
        if i not in received:
            received[i] = dict(raw, decision='unfinished')
        else:
            k.check(all(received[i][key] == value for key, value in raw.items()), 'dispatch mismatch')
    k.check(set(issued) == {i for i, r in received.items() if r['decision'] in ('submit', 'unfinished')},
            'missing dispatch')
    return [received[i] for i in sorted(received)]


def trial(info, index, row, evidence, raw_actions, tree, timeout):
    slots, start = info['get_offsets_s'], row['start_ns']
    k.check(len(raw_actions) <= len(slots), 'unexpected GET')
    actions = [action(r, i, start + slots[i-1]*k.NS, start + 60*k.NS)
               for i, r in enumerate(raw_actions, 1)]
    completed = sum(x['decision'] == 'submit' for x in actions)
    met = (completed == len(slots) and
           all(x['flushed_ns'] - x['planned_ns'] <= DELAY for x in actions))
    if evidence:
        stream = timed.operations(evidence['operations'])
        data = Counter({size: count for (event, size), count in stream.items()
                        if event == 'encrypt' and size >= 32768})
        expected = Counter({CAP+80: completed*(SIZE//CAP), SIZE%CAP+80: completed})
        k.check((not stream if info['provider'] == 'software' else data == expected)
                and not any('fallback' in event and size >= 32768 for event, size in stream)
                and evidence['read_full_completions_in_window'] == completed*(SIZE//CAP),
                'invalid full-size or residual counts')
    if row['status'] == 'success':
        k.check(met and tree['worker_cpu_ns'] and not row['censored']
                and row['smb_verified_bytes'] == info['planned_bytes'], 'unmatched schedule')
    return k.reasons(dict(mode='scheduled_gets', sequence=index, arm=info['provider'], attempt=1,
                          provider_evidence=evidence, worker=tree, actions=actions,
                          smb_target_bytes=info['planned_bytes'], nfs_target_bytes=None,
                          get_bytes=SIZE, get_offsets_s=slots, max_dispatch_delay_ns=DELAY,
                          schedule_met=met, completed_gets=completed, gaps_include_waits=True,
                          smb_residency=None, health_timeout_request=timeout),
                     'not_observed', nfs_target_bytes='fixed_offer_only',
                     health_timeout_request='not_applicable', smb_residency='not_measured_after_preparation')


def read_case(directory, index, info, proofs, session):
    meta = cases.metadata(directory / 'case.json')
    k.check(meta['sequence'] == index and meta['provider_arm'] == info['provider']
            and meta['seconds'] == 60 and meta['read_max_bytes'] == CAP
            and meta['nfs_offer'] == 8 and meta['replica'] == meta['pair'] == info['replica']
            and meta['program'] == info and meta['comparison'] == 'scheduled-gets', 'program mismatch')
    markers, timeout = timed.guard_log(directory)
    receipt = cases.metadata(directory / 'attempt.json')
    stop = None if receipt['eligible'] else ('heartbeat_expired' if timeout else 'incomplete')
    provider, evidence = timed.read_proof(directory, info, proofs, stop)
    src = cases.record(directory, session, stop, extended=True)
    src['pair_id'] = timed.pair_id(session, info)
    src['snapshots']['markers'] = markers
    phase, = cases.lines(directory / 'phases.jsonl') or [{}]
    if not receipt['eligible']:
        src['censored'] = True
        if 'nfs_bytes' in phase:
            src['nfs_bytes'] = phase['nfs_bytes']
            if phase['nfs']['verified']:
                src['nfs_verified_bytes'] = phase['nfs_bytes']
        src.setdefault('tcp', {})
        for protocol in ('smb', 'nfs'):
            src['tcp'].setdefault(protocol, k.socket_delta([], protocol))
    tables = k.physical([src])
    row = tables['windows'][0]
    tree = read_worker(phase, receipt, row)
    x = trial(info, index, row, evidence, read_actions(directory), tree, timeout)
    row['cesa_trial'] = x
    if tree['worker_cpu_ns'] is not None:
        row['worker_cpu_ns'] = tree['worker_cpu_ns']
        del row['missing_reason']['worker_cpu_ns']
    if provider:
        row['provider'] = provider
        del row['missing_reason']['provider']
    if receipt['eligible']:
        k.check(row['smb_verified_bytes'] == receipt['verified_bytes']
                and row['nfs_verified_bytes'] == receipt['nfs_verified_bytes'], 'verified work')
    return tables


def manifest(revision, session, runner, rows, pilot, reduced):
    k.check(re.fullmatch('[a-f0-9]{40}', revision) and RUNNERS[session] == runner,
            'result or runner hash')
    k.check(type(pilot) is bool and type(reduced) is bool, 'cohort flags')
    batch = RUNS[session]
    m = k.manifest(batch, k.ETH)
    m.update(dtb_sha=k.DTB, build_source='kernel_notes', guard_version=k.GUARD,
             missing_reason={}, profile=batch, extension='cesa-trial-1', fit_allowed=False,
             validation_only=False, snapshot_version=1, runner_sha256=runner,
             samba_sha=revision, preflight_batch=timed.preflight.BATCH,
             preflight_manifest_sha256=sha256((timed.PROBE / 'manifest.json').read_bytes()).hexdigest(),
             clocksource='orion_clocksource', percentile_method='nearest_rank',
             pilot=pilot, reduced=reduced, measure_sha256=timed.RUNNER)
    m['units'].update(cpu_ticks='CLK_TCK', mem_available_kib='KiB', write_sectors='512 B')
    m['clock'].update(worker='nas-uptime', dispatch='client-monotonic')
    m['inventory'] = [dict(info, sequence=i, status=rows[i-1]['status'] if i <= len(rows) else 'not_started')
                      for i, info in enumerate(schedule(pilot, reduced), 1)]
    return m


def validate(path):
    m, data = k.read(path)
    del m['file_hashes']
    session, = [s for s, name in RUNS.items() if name == m['batch_id']]
    rows = data['windows']
    expected = manifest(m['samba_sha'], session, m['runner_sha256'], rows, m['pilot'], m['reduced'])
    k.check(k.encode(m) == k.encode(expected) and set(data) == {'windows', 'tcp'}, 'matched manifest')
    proofs = timed.references()
    plan = schedule(m['pilot'], m['reduced'])
    k.check(0 < len(rows) <= len(plan) and len(data['tcp']) == 2*len(rows)
            and all(w['status'] == 'success' for w in rows[:-1])
            and (len(rows) == len(plan) or rows[-1]['status'] != 'success'), 'missing attempt')
    for i, row in enumerate(rows, 1):
        info = plan[i-1]
        x = row['cesa_trial']
        tree = worker(point(x['worker']['first']), point(x['worker']['last']), row)
        evidence = timed.check_base(row, data['tcp'][2*i-2:2*i], session, i, proofs, info, tree['worker_cpu_ns'])
        timeout = x['health_timeout_request']
        if timeout is not None:
            k.check(k.count(timeout) and row['stop_reason'] == 'heartbeat_expired', 'guard')
        rebuilt = trial(info, i, row, evidence, x['actions'], tree, timeout)
        k.check(k.encode(x) == k.encode(rebuilt), 'unexpected scheduled GET or worker fields')
    return data


def write(path, source, session, revision):
    program = cases.metadata(source / 'matched-program.json')
    runner = program['source_sha256']['matched.py']
    k.check(program['source_sha256']['measure.py'] == timed.RUNNER, 'wrong measurement runner')
    proofs = timed.references()
    meta = cases.metadata(source / 'run.json')
    pilot, reduced = next((p, r) for p in (False, True) for r in (False, True)
                          if program['plan'] == schedule(p, r))
    k.check(meta['seconds'] == 60 and meta['preflight_proofs'] == proofs
            and meta['plan'] == program['plan'], 'program mismatch')
    k.check(cases.metadata(source / 'cleanup.json')['verified'] is True, 'cleanup')
    output = dict(windows=[], tcp=[])
    for i, directory in enumerate(sorted(source.glob('case-*')), 1):
        k.check(directory.name == f'case-{i:02d}' and i <= len(meta['plan']), 'unexpected case')
        tables = read_case(directory, i, meta['plan'][i-1], proofs, session)
        for key in output:
            output[key].extend(tables[key])
    m = manifest(revision, session, runner, output['windows'], pilot, reduced)
    timed.publish(path, output, m, validate)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch', type=Path)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--session', type=int, choices=tuple(RUNS))
    parser.add_argument('--samba-sha')
    args = parser.parse_args()
    if args.source:
        if not (args.session and args.samba_sha):
            parser.error('specify --session and --samba-sha')
        write(args.batch, args.source, args.session, args.samba_sha)
    print(args.batch.name, dict(Counter(w['status'] for w in validate(args.batch)['windows'])))
