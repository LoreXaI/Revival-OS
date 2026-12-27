#!/usr/bin/env python3
"""Replay a frozen branch census from local Git objects. No fetch or checkout."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess


def git(*args):
    return subprocess.check_output(['git', *args], cwd=Path(__file__).parent)


def tree(sha):
    return dict(reversed(entry.split(b'\t', 1)) for entry in
                git('ls-tree', '--full-tree', '-rz', sha).split(b'\0') if entry)


def make(snapshot, base):
    current = tree(base)
    output = {}
    for branch, sha in sorted(snapshot.items()):
        fork = git('merge-base', base, sha).decode().strip()
        before, after = tree(fork), tree(sha)
        paths = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
        counts = Counter()
        records = []
        for path in paths:
            b, t, c = before.get(path), after.get(path), current.get(path)
            if t == c:
                group = 'same'
            elif b == c:
                group = 'branch_only'
            else:
                group = 'diverged'
            counts[group] += 1
            records.append(b'\0'.join([path, b or b'-', t or b'-', c or b'-', group.encode()]))
        output[branch] = dict(commit=sha, fork=fork, ancestor=fork == sha, changed=len(paths),
                              same=counts['same'], branch_only=counts['branch_only'],
                              diverged=counts['diverged'],
                              index_sha256=sha256(b'\0\0'.join(records)).hexdigest())
    return output


def audit(folder, published=False):
    receipt = json.loads((folder/'branches.json').read_bytes())
    scope = ('remote',) if published else ('local', 'remote')
    for side in scope:
        source = receipt[side]
        if source != make({name: row['commit'] for name, row in source.items()}, receipt['base']):
            raise ValueError(side)
    with (folder/'decisions.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    names = {row['branch'] for row in rows}
    if (names != receipt['local'].keys() | receipt['remote'].keys() or len(rows) != len(names)
            or any(not r['decision'] or not r['evidence'] for r in rows)):
        raise ValueError('incomplete decisions')
    for branch, review in receipt['comparisons'].items():
        if receipt['local'][branch]['commit'] != review['commit']:
            raise ValueError('review commit')
        if published and branch not in receipt['remote']:
            continue
        for path, pair in review['blob_ids'].items():
            for side, sha in [('branch', review['commit']), ('candidate', receipt['base'])]:
                if pair[side] and git('rev-parse', sha+':'+path).decode().strip() != pair[side]:
                    raise ValueError(path)
    count = len(receipt['remote']) if published else len(names)
    print(count, 'experimental histories verified,', len(names)-count, 'local-only histories omitted')


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('folder', type=Path)
    cli.add_argument('--published', action='store_true', help='only recheck trees available on GitHub')
    args = cli.parse_args()
    audit(args.folder, args.published)
