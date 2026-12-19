"""Offline publication of measured windows. No decisions can be inferred here."""
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).parent
SPLIT_SHA = '5ba80c29ac5eeb7e3deada4e7ea7a082525ed077b76f2778f4812932e79d12c0'
NS = 10**9


def check(ok, what):
    if not ok:
        raise ValueError(what)


def sessions():
    source = (HERE / 'split.json').read_bytes()
    check(sha256(source).hexdigest() == SPLIT_SHA, 'split digest')
    groups = {}
    for split, families in json.loads(source).items():
        for family, ids in families.items():
            for sid in ids:
                check(sid not in groups, 'session crosses splits')
                groups[sid] = (split, family)
    return groups


def observations():
    manifest = json.loads((HERE / 'sources.json').read_text())
    source = (HERE / 'observations.jsonl').read_bytes()
    check(sha256(source).hexdigest() == manifest['observations_sha256'], 'physical digest')
    rows = [json.loads(line) for line in source.splitlines()]
    check({x['session'] for x in rows} == set(sessions()), 'session coverage')
    return rows


def add_physical(campaign):
    """One local elapsed axis per source window. Session grouping remains intact."""
    groups = sessions()
    for x in observations():
        sid = x['session']
        split, family = groups[sid]
        config = x['config']
        scenario = dict(family_id='physical-' + family, workload=x['load'],
                        arrival_model='observed_aggregate', duration_ns=x['duration_ns'],
                        hardware_revision='TS-419P+ 88F6282', topology={'cores': 1},
                        offered_load=x.get('offered_load', {}))
        run = dict(source_kind='physical', session_id=sid, split=split,
                   replica=x['index'], status=x['status'], stop_reason=x.get('stop_reason'),
                   coverage_ns=x['coverage_ns'], formula_version='physical-1',
                   assumptions=dict(source='adapters/physical/sources.json',
                                    window=x['index'], **x.get('context', {})))
        window = dict(x['window'], window_id='w0', start_ns=0, end_ns=x['coverage_ns'])
        campaign.add(scenario, config, run, [window], [x['outcome']])
