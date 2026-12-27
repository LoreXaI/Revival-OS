# SPDX-License-Identifier: GPL-3.0-or-later
"""Blind prospective ETH-06 comparison. No transport, model selection or fit."""
from hashlib import sha256
import json
import re
from math import isfinite

from . import supplement95 as s


def unpack(raw, pin):
    s.require(sha256(raw).hexdigest() == pin, 'frozen projection')
    doc = json.loads(raw)
    s.require(doc['schema'] == 'eth06-prospective-95-v1' and doc['observations'] == 0
              and doc['fit_allowed'] is False, 'phase')
    s.require([r['spec'] for r in doc['rows']] == s.plan(), 'plan')
    return doc


def project(workload, *, rx=None, smb=None, concurrent=None):
    """Use only outputs of the corresponding supplement95 reductions."""
    s.require(workload in s.ORDERS and
              (rx is not None, smb is not None, concurrent is not None) ==
              (workload != 'smb', workload != 'rx', workload == 'mixed'), 'services')
    system = (rx if rx is not None else smb)['system']
    metrics = {}
    if rx is not None:
        metrics.update(rx_ns=rx['duration_ns'], rx_MiB_s=rx['MiB_s'],
                       rx_first_MiB_ns=rx['progress_ns'][0])
    if smb is not None:
        metrics.update(smb_ns=smb['duration_ns'], smb_MiB_s=smb['MiB_s'],
                       smb_first_ns=smb['gaps_ns'][0], smb_gap_ns=max(smb['gaps_ns'][1:]),
                       smb_ge500ms=smb['ge500ms'])
    if concurrent is not None:
        metrics.update(https_ns=concurrent['https_duration_ns'],
                       https_MiB_s=concurrent['https_MiB_s'],
                       https_first_ns=concurrent['https_first_ns'],
                       https_gap_ns=concurrent['https_max_gap_ns'])
        metrics.update({f'margin_{i}_ns': n for i, n in enumerate(concurrent['margins_pc_ns'])})
    # Differences only. Wider OS counters and artificial service CPU have different scopes.
    metrics.update(busy_ms=system['busy_ms'], softirq_ms=system['softirq_ms'])
    return metrics


def error(expected, actual):
    s.require(all(type(v) in (float, int) and isfinite(v) for v in (expected, actual)), 'metric')
    return dict(predicted=expected, observed=actual, signed=actual-expected,
                absolute=abs(actual-expected))


def check_receipt(spec, r):
    s.require(all(re.fullmatch('[a-f0-9]{64}', r[key]) for key in ('boot_sha256', 'manifest_sha256')),
              'missing identity')
    s.require(r['campaign'] == 'eth06-95' and
              json.dumps(r['spec'], sort_keys=True) == json.dumps(spec, sort_keys=True),
              'other campaign or order')
    s.require(r['fit_allowed'] is False and r['admitted'] is True, 'not admitted')
    s.require(all(r[k] is True for k in ('coverage', 'integrity', 'postflight', 'released')),
            'unconfirmed closure')
    s.require(r['outer_before'] == r['outer_after'] == s.BASE
            and r['inner_before'] == r['inner_after'] == spec['selectors']
            and r['probes_off'] is True, 'profile drift')


def score(raw, pin, boot_proof, receipts):
    """Caller verifies manifests and boot proof, then supplies all 12 slots in order.

    Leave a missing slot as None. No interpolation or partial factorial verdict.
    Keep per-slot errors even when another slot was lost.
    """
    doc = unpack(raw, pin)
    s.require(sha256(boot_proof).hexdigest() == doc['boot_proof_sha256'], 'boot proof')
    s.require(len(receipts) == len(doc['rows']), 'missing slots')
    proof = json.loads(boot_proof)
    ids = re.findall(r'(?m)^identity boot_sha256=([a-f0-9]{64}) ', proof['stdout'])
    s.require(proof['result'] == 'verified' and proof['rc'] == 0 and len(ids) == 1, 'boot identity')
    admitted = [r for r in receipts if r is not None]
    s.require(len({r['manifest_sha256'] for r in admitted}) == len(admitted)
              and all(r['boot_sha256'] == ids[0] for r in admitted), 'reused receipt or boot drift')
    cells, groups = [], {}
    for offset, workload in enumerate(s.ORDERS):
        actual, expected = {}, {}
        cases = receipts[4*offset:4*offset+4]
        for j, r in enumerate(cases, 4*offset):
            row = doc['rows'][j]
            if r is None:
                cells.append(None)
                continue
            check_receipt(row['spec'], r)
            m = row['spec']['selectors']
            values = r['metrics']
            s.require(set(values) == set(row['timing']) | set(row['delta_only']), 'metric set')
            s.require(all(type(v) in (float, int) and isfinite(v) for v in values.values()),
                      'metric')
            cells.append({k: error(v, values[k]) for k, v in row['timing'].items()})
            actual[m] = values
            expected[m] = {**row['timing'], **row['delta_only']}
        if None in cases:
            groups[workload] = None
            continue
        s.block(workload, cases)
        group = groups[workload] = {}
        for key in expected[s.BASE]:
            ref, obs = [s.contrasts({m: d[m][key] for m in s.MODES}) for d in (expected, actual)]
            group[key] = {k: dict(**error(ref[k], obs[k]), absolute_if_zero=abs(obs[k]))
                          for k in ref}
    return dict(cells=cells, contrasts=groups, fit_allowed=False)
