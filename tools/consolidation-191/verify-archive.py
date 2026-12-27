#!/usr/bin/env python3
"""Check the annotated archive tags of an ordinary complete clone, without network."""
import csv
from pathlib import Path
import subprocess as sp


def git(*args):
    return sp.check_output(['git', *args], cwd=Path(__file__).parent, text=True).strip()


def main():
    directory = Path(__file__).resolve().parents[2]/'wiki/docs/testing/evidence/p4/installazione-96-v1'
    with (directory/'rami.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    active = {r['ramo'] for r in rows if not r['tag']}
    if (active != {'main', 'maintenance/1.90', 'candidate/1.91', 'experimental/kirkwood-sim'}
            or len(rows) != 23 or len({r['ramo'] for r in rows}) != 23):
        raise ValueError('branch inventory')
    for row in rows:
        tip = row['commit_prima']
        if git('cat-file', '-t', tip) != 'commit':
            raise ValueError(tip)
        if row['tag']:
            ref = 'refs/tags/'+row['tag']
            if (row['tag'] != 'archive/191-96/'+row['ramo'] or git('cat-file', '-t', ref) != 'tag'
                    or git('rev-parse', ref) != row['oggetto_tag'] or git('rev-parse', ref+'^{}') != tip):
                raise ValueError(ref)
    print('PASS 19 annotated tags, 23 original tips, 4 continuing branches in the manifest')


if __name__ == '__main__':
    main()
