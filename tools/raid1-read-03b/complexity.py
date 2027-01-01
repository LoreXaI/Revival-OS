"""Static source comparison of READ-03 ADAPTIVE and the four READ-03B patches.

Usage: python3 -B complexity.py SERIES
or: python3 -B complexity.py native.patch bounded.patch near.patch compact.patch

Count substantive C source lines and lexical decisions (if, ?:, &&, ||).
Braces alone, comments and preprocessor lines do not count. A changed line
counts once. In each hunk ignore unchanged code reindented or given braces.
Includes declarations and compile-time checks. No optimizer assumptions.
The diagnostic controller is reported separately, never in the denominator.
This is a source comparison, not cycles, instruction count or firmware size.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

OLD = Path(__file__).resolve().parent.parent/'raid1-read-03'
PINS = {
    'ra.inc': '1d64b4cdf1458b39e89a6484083906e7f57d81f8cf760c0a8b2c96ecc4b68413',
    'adaptive.inc': '072a44fc6fe1d5d29e2e495dc19a6ae954995b7c625c02ea513f5abdee18fb3b',
    'apply.py': 'f2596d962bb44891386a445dc7997a40f92670cf95b1f85933d86a7842b3aaf7',
}
NAMES = ('native', 'bounded', 'near', 'compact')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def lines(text):
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    for row in text.splitlines():
        row = row.strip().strip('{}').strip()
        if row and not row.startswith(('#', '* @', '//')):
            yield row


def measure(text):
    rows = list(lines(text))
    code = '\n'.join(rows)
    branches = len(re.findall(r'\bif\b|\?', code))
    short = len(re.findall(r'&&|\|\|', code))
    return dict(lines=len(rows), branches=branches, decisions=branches+short)


def reference():
    # Auditable, inclusive one-based slices of the frozen files. No third-party
    # parser. Hold the source pins because a shift would invalidate the slices.
    def take(name, *spans):
        data = (OLD/name).read_bytes()
        if digest(data) != PINS[name]:
            raise ValueError(f'review line ranges in {name}')
        rows = data.decode().splitlines()
        return '\n'.join(line for a, b in spans for line in rows[a-1:b])

    # Exclude v3_stat increments, but retain cap behavior and the busy checks.
    policy = take('adaptive.inc', (4, 28), (30, 33), (35, 43), (45, 83), (88, 90))
    # Keep eligibility (including checks performed once on arm), BD conflict,
    # second-reader exclusion, synchronization, training and submission.
    # Omit pin/owner plumbing, telemetry, GROW, runtime mode tests and drain.
    select = take('ra.inc', (19, 20), (22, 23), (119, 124), (135, 135),
                  (138, 141), (203, 214), (218, 222), (226, 227), (230, 236),
                  (238, 241), (244, 244), (253, 254), (260, 261), (279, 279),
                  (285, 285), (289, 290))
    select = select.replace('v3_mode == V3_ADAPTIVE &&', '').replace('v3_fence || ', '')
    hooks = take('apply.py', (22, 22), (26, 31), (34, 34))
    # Control includes proc, counters and mode switching. Exclude the two
    # GROW-only branches. This separate estimate is not production code.
    control = take('ra.inc', (13, 18), (21, 21), (25, 28), (32, 110), (114, 118),
                   (125, 134), (136, 136), (143, 199), (215, 217), (223, 225),
                   (245, 252), (255, 256), (259, 259), (262, 262), (280, 284),
                   (286, 286))
    control += '\n' + take('adaptive.inc', (29, 29), (34, 34), (44, 44), (84, 87))
    control += '\n' + take('apply.py', (32, 33))
    return dict(net=measure('\n'.join((policy, select, hooks))),
                adaptive_helpers=measure(policy), selector_and_hooks=measure(select+'\n'+hooks),
                separate_control_estimate=measure(control))


def production(path):
    data = path.read_bytes()
    diff = data.decode()
    if 'v3_' in diff or ('rr_step(' not in diff and ('rr_decide(' not in diff or 'rr_miss(' not in diff)):
        raise ValueError(f'not a production patch: {path}')
    chunks = []
    for hunk in re.split(r'^@@ .*?@@.*?$', diff, flags=re.M)[1:]:
        def side(prefix):
            return lines('\n'.join(row[1:] for row in hunk.splitlines()
                                   if row.startswith(prefix) and not row.startswith(prefix*3)))
        old = Counter(side('-'))
        for row in side('+'):
            if old[row]:
                old[row] -= 1
            else:
                chunks.append(row)
    return dict(sha256=digest(data), net=measure('\n'.join(chunks)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', type=Path, nargs='+')
    paths = parser.parse_args().paths
    if len(paths) == 1 and paths[0].is_dir():
        paths = [paths[0]/(n+'.patch') for n in NAMES]
    if sorted(p.name for p in paths) != sorted(n+'.patch' for n in NAMES):
        parser.error('specify SERIES or native.patch bounded.patch near.patch compact.patch')
    old = reference()
    result = {'03_adaptive': old}
    for path in sorted(paths, key=lambda p: NAMES.index(p.stem)):
        item = production(path)
        item['reduction_pct'] = {k: round(100*(1-v/old['net'][k]), 2)
                                 for k, v in item['net'].items()}
        item['halved'] = {k: 2*v <= old['net'][k] for k, v in item['net'].items()}
        result[str(5+NAMES.index(path.stem))+'_'+path.stem] = item
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
