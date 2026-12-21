# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-W04, precommitted tests of remaining receive credit in QEMU."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path

from . import verify_limit as base
from .verify_edge import edge, MSS
from .verify_window import check

PLAN = 'f22ea97f301b09aa1952ea37d1dc6586ade96e659867e8be2a41dcdbc83d2d1a'
RUNNER = '5803be88854c13fb8f5e8c160fc06c9d2ed9180d312ce561aec4ec836c1be160'


def runner():
    code = base.LIMIT.read_bytes().replace(base.PLAN.encode(), PLAN.encode())
    code = code.replace(b'(65535,49152,32768)', b'(38968, 39224, 44760, 45016)')
    check(sha256(code).hexdigest() == RUNNER, 'trial script drift')
    return code


def predict(w):
    # Only for long writes and a nonintegral final segment.
    check(type(w) is int and w >= 2*MSS and w % MSS != 0, 'outside scope')
    k = w // (2*MSS)
    prefix = 2*k*MSS
    residual = w-prefix
    return dict(goal_segments=k, remaining_B=residual, visible_ack_B=prefix,
                expected_end_B=w+prefix if residual < MSS else w,
                expected_space_B=0 if residual < MSS else prefix)


def score(cuts, w):
    check(len(cuts) == 10, 'complete READ count')
    prediction = predict(w)
    def hits(end):
        return sum(c is not None and c['end_B'] == end and
                   c['space_after_B'] == w+prediction['visible_ack_B']-end
                   for c in cuts[1:])
    return dict(first_read=cuts[0], following=cuts[1:],
                matched=hits(prediction['expected_end_B']),
                always_advance=hits(w+prediction['visible_ack_B']),
                never_advance=hits(w))


def review(path, sample):
    check(base.digest(path) == PLAN, 'plan')
    plan = json.loads(path.read_bytes())
    check(base.digest(base.BASE) == plan['base_runner_sha256'], 'base')
    runner()
    check(sorted(sample) == list('abcd'), 'cases')
    keys = ('images', 'service', 'samba', 'qk_inputs', 'libraries', 'scenario', 'driver', 'runner')
    runs = []
    for case in plan['runs']:
        data = sample[case['id']]
        check(all(data['result'][k] == sample['a']['result'][k] for k in keys), 'setup drift')
        base.check_arm(case, data, plan_digest=PLAN, runner_digest=RUNNER)
        w = case['advertised_B']
        check(predict(w).items() <= case.items(), 'prediction drift')
        cuts = [edge(row, w) for row in data['result']['reads'][:-1]]
        runs.append(dict(id=case['id'], window_B=w, **score(cuts, w)))
    return dict(plan_sha256=PLAN, source_kind='emulated', fit_allowed=False,
                verdict='supported' if min(run['matched'] for run in runs) >= 8 else 'mixed',
                runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--pack', type=Path)
    args = parser.parse_args()
    sample = base.pack(args.pack) if args.pack else json.loads(gzip.decompress(args.archive.read_bytes()))
    result = review(args.plan, sample)
    if args.pack:
        raw = json.dumps(sample, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        with args.archive.open('xb') as f:
            f.write(gzip.compress(raw, mtime=0))
    print(json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False))


if __name__ == '__main__':
    main()
