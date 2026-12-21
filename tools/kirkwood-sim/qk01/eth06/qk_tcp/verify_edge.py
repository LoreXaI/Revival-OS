# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-W03. Evaluate the first interior cut against the visible ACK edge."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path

from . import verify_limit as base
from .verify_window import check

PLAN = 'cb0d8be0e7c3db6e8f68d8eafd80a68a9b656b63362620d16dc33955d4912de8'
RUNNER = '3a853705e0d54dc9c7cec5bdc474cf87ac7215560c255bd5cde57e521c529406'
MSS = 1448


def runner():
    """Rebuild the exact trial script, preserving the W02 inputs."""
    code = base.LIMIT.read_bytes().replace(base.PLAN.encode(), PLAN.encode())
    code = code.replace(b'(65535,49152,32768)', b'(31728,31984,32768)')
    check(sha256(code).hexdigest() == RUNNER, 'trial script drift')
    return code


def edge(row, window):
    for cut in row['short_segments']:
        if cut['end_B'] < row['direct_tcp_B']:
            space = cut['space_after_B']
            return dict(end_B=cut['end_B'], size_B=cut['size_B'], space_after_B=space,
                        ack_B=cut['end_B'] + space - window)
    return None


def count(cuts, ack):
    check(len(cuts) == 10, 'complete READ count')
    return sum(cut is not None and cut['space_after_B'] == 0 and
               cut['ack_B'] == ack for cut in cuts[1:])


def verdict(runs):
    if any(runs[i]['fixed'] < 8 for i in (0, 2, 3)):
        return 'mixed'
    if runs[1]['floor'] >= 8:
        return 'floor'
    if runs[1]['fixed'] >= 8:
        return 'fixed'
    return 'mixed'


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
        cuts = [edge(row, w) for row in data['result']['reads'][:-1]]
        counts = {}
        for label, blocks in [('floor', w // MSS), ('fixed', 22)]:
            ack = MSS * blocks
            check(ack == case['ack_'+label+'_B'] and w+ack == case['end_'+label+'_B'], 'model')
            counts[label] = count(cuts, ack)
        runs.append(dict(id=case['id'], window_B=w, first_read=cuts[0],
                         following=cuts[1:], **counts))
    return dict(plan_sha256=PLAN, source_kind='emulated', fit_allowed=False,
                verdict=verdict(runs), runs=runs)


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
