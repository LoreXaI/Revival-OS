# SPDX-License-Identifier: GPL-3.0-or-later
"""Report S7 quiet supervision cycles. Names are ordered fixture hypotheses.

Run python3 -B tools/opt-03/idle_report.py [idle.json] [--markers witness.json].
The supplied idle-v1 attachment is the default. For native, optionally give
a separate normalized witness from FD7, in the same time base as S7:
{"profile":"native","traces":[{"sha256":"<sanitized trace SHA256>",
 "cycles":[{"start_ns":210,"stop_ns":410,"reason":"ok","mask":31,
            "fallback":0,"rc":0}]}]}
Keep even negative markers. Both ends must belong to the running supervisor
before its sleep fork. The caller must attest the marker source and clock.
Shell has no marker. No profile proves service quality from the tree.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import idle
from idle import check, family, fixture

PUBLIC = Path(__file__).resolve().parents[2] / 'wiki/docs/testing/evidence/opt-03/idle-v1/idle.json'
REF_SHA = '6d76bc1cae44c88cb3350be4a74991a4fde1b0b76f7f92c1c9a09530203903cf'
NS = ('current_ns', 'vector_ns', 'residual_ns')
REASONS = {'ok', 'service', 'lock', 'busy', 'control', 'array', 'snapshot', 'storage',
           'boot', 'intent', 'intent_changed', 'changed', 'shutdown', 'deadline'}
# Focus sets overlap branches and each other. In particular id.web is also HTTPS.
FOCUS = {
    'timer_setup': {'sleep 15'},
    'timeout_fork': {'timeout.fork'},
    'watchdog': {'timeout.watchdog'},
    'id': {'id -u', 'id.web'},
    'id_u': {'id -u'},
    'mkdir': {'mkdir -p'},
    'flock': {'flock -n 9', 'flock -n 8', 'flock 8'},
    'worker_lock': {'worker_lock'},
    'https_port': {'https_port', 'ls.endpoint', 'awk.endpoint', 'stat.endpoint',
                   'id.web', 'printf.hex', 'awk.tcp'},
    'https_match': {'grep.https'},
    'address': {'ip', 'awk.interface', 'address_hex', 'printf.address', 'awk.address'},
}
FOCUS['id_u_mkdir_flock'] = FOCUS['id_u'] | FOCUS['mkdir'] | FOCUS['flock']


def sum_ns(items):
    return {k: sum(x[k] for x in items) for k in NS}


def aggregate(members):
    missing = [m['id'] for m in members if m['tail'] is None]
    body = sum_ns(members)
    tail = None if missing else sum_ns([m['tail'] for m in members])
    return dict(ids=[m['id'] for m in members], missing=missing, body=body, tail=tail,
                with_tail=None if missing else sum_ns([body, tail]))


def marker_list(witness, packed):
    check(set(witness) == {'sha256', 'cycles'} and witness['sha256'] == packed['sha256'],
          'witness digest or fields')
    markers = witness['cycles']
    check(type(markers) is list, 'witness cycles')
    last = 0
    for m in markers:
        keys = {'start_ns', 'stop_ns', 'mask', 'fallback', 'rc'}
        check(set(m) == keys | {'reason'} and all(type(m[k]) is int for k in keys)
              and 0 <= m['mask'] <= 31 and m['fallback'] in (0, 1)
              and m['rc'] in (0, 1) and isinstance(m['reason'], str)
              and m['reason'] in REASONS, 'invalid cycle marker')
        check(last < m['start_ns'] < m['stop_ns'], 'marker clock or overlap')
        last = m['stop_ns']
    return markers


def outcome(cycle, markers, birth, runs, vectors):
    lo, hi = cycle['start_ns'], cycle['end_ns']
    matches = [m for m in markers if m['start_ns'] < hi and lo < m['stop_ns']]
    if not matches:
        return 'missing_marker', None
    if len(matches) != 1:
        return 'ambiguous_marker', None
    m, = matches
    if not (lo <= m['start_ns'] < m['stop_ns'] < birth and
            all(any(a <= m[k] < b for a, b in runs)
                and not any(a <= m[k] < b for a, b in vectors)
                for k in ('start_ns', 'stop_ns'))):
        return 'misaligned_marker', None
    ok = (m['reason'], m['mask'], m['fallback'], m['rc']) == ('ok', 31, 0, 0)
    return ('confirmed_noop' if ok else 'rejected_marker'), m


def ledger(cycle, rows, root, profile, markers, runs):
    lo, hi = cycle['start_ns'], cycle['end_ns']
    members = cycle['members']
    ids = {root: 0}
    births = [None]
    for t, p, _, e, a in rows:
        if e == 3 and p in ids and lo <= t < hi:
            i = len(ids)
            check(i < len(members) and members[i]['creator'] == ids[p], 'creator')
            ids[a[0]] = i
            births.append(t)
    check(len(ids) == len(members), 'birth order')
    if profile == 'native':
        _, _, _, vectors = family.tree(rows, root)
        status, marker = outcome(cycle, markers, births[-1], runs, vectors)
    else:
        status, marker = 'shape_only', None
    tail = cycle['tail']
    later = {m['id']: m for m in tail['members']}
    output = []
    for m in members:
        i = m['id']
        late = later.get(i, {})
        end = late.get('end_ns')
        extra = None if i in tail['missing'] else {k: late.get(k, 0) for k in NS}
        output.append(dict(**m, birth_ns=births[i], tail=extra, tail_end_ns=end,
                           with_tail=None if extra is None else sum_ns([m, extra])))
    total = aggregate(output)
    check(total['body'] == sum_ns([cycle]) and total['missing'] == tail['missing']
          and (total['tail'] == sum_ns([tail]) if tail['complete'] else total['tail'] is None),
          'tail reconciliation')
    branches = {}
    for branch, values in cycle['branches'].items():
        group = aggregate([m for m in output if m['branch'] == branch])
        check(group['body'] == sum_ns([values]), 'branch reconciliation')
        branches[branch] = dict(children=values['children'], **group)
    focus = {name: aggregate([m for m in output if m['hypothesis'] in labels])
             for name, labels in FOCUS.items()}
    return dict(start_ns=lo, end_ns=hi, elapsed_ns=hi-lo,
                outside_family_ns=hi-lo-cycle['current_ns'], children=len(output)-1,
                outcome=status, marker=marker, members=output, total=total,
                branches=branches, focus=focus)


def replay(data, witness=None):
    profile = data['profile']
    check(profile in (*fixture.PROFILES, 'native'), 'profile')
    if profile == 'ref':
        check(fixture.shape('ref') == family.REFERENCE and
              tuple(m['proposed'] for m in fixture.expected('ref')) == family.LABELS,
              'reference drift')
    traces = data['traces']
    check(isinstance(traces, list) and traces and
          len({t['sha256'] for t in traces}) == len(traces), 'missing or repeated trace')
    if witness is not None:
        check(profile == 'native' and witness['profile'] == profile and
              len(witness['traces']) == len(traces), 'native witness required')
    results = []
    for i, trace in enumerate(traces):
        blob = family.physical.restore(trace)
        tasks = trace['tasks']
        check('supervise' in tasks and all(type(n) is int and n > 0 for n in tasks.values())
              and len(set(tasks.values())) == len(tasks), 'ambiguous role')
        root = tasks['supervise']
        _, rows = family.trace.unpack(blob)
        markers = [] if witness is None else marker_list(witness['traces'][i], trace)
        runs = [(a, b) for a, b, p in idle.schedule(rows) if p == root]
        cycles = [ledger(c, rows, root, profile, markers, runs)
                  for c in idle.quiet(blob, root, profile)]
        results.append(dict(sha256=trace['sha256'], cycles=cycles,
                            unmatched_markers=len(markers)-sum(c['marker'] is not None for c in cycles),
                            confirmed_noops=sum(c['outcome'] == 'confirmed_noop' for c in cycles)))
    return dict(profile=profile, traces=results, limits=[
        'Ordered fixture hypotheses only. S7 does not record exec or status.',
        'Residual is scheduled time minus softirq vectors. Hard IRQ and probe cost remain.',
        'Branches partition the family. Focus sets overlap. Missing tails have no total.',
        'Timer is sleep setup only. Tails exclude root and sleep and require observed exits.',
        'No matched cycle is missing evidence, not zero cost. Native success needs FD7.'])


def unique(pairs):
    record = dict(pairs)
    check(len(record) == len(pairs), 'duplicate JSON key')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path, default=PUBLIC)
    parser.add_argument('--markers', type=Path)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if args.source.resolve() == PUBLIC.resolve():
        check(sha256(raw).hexdigest() == REF_SHA, 'reference attachment')
    markers = json.loads(args.markers.read_bytes(), object_pairs_hook=unique) if args.markers else None
    print(json.dumps(replay(json.loads(raw, object_pairs_hook=unique), markers), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
