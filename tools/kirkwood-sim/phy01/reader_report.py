# SPDX-License-Identifier: GPL-3.0-or-later
"""Functional summary only. The test machine supplied the page cache."""
from pathlib import Path
import json
from hashlib import sha256
import sys


def reduce_run(path):
    raw=(path/'results.json').read_bytes()
    record=json.loads(raw)
    result=dict(source_sha256=sha256(raw).hexdigest(), fixture_sha256=record['fixture_sha256'],
                host_functional_only=True,arms={})
    for target in ('arm','host'):
        data=record['arms'][target]
        if not data['immutable'] or len(data['veto'])!=23:
            raise ValueError('incomplete validation')
        for label,series in data['series'].items():
            if ''.join(row['arm'] for row in series)!='NNNSSN':
                raise ValueError('A/A ABBA')
            for row in series:
                if not (row['ok'] and row['verified_B']==128*2**20 and len(row['step_ns'])==128 and
                        row['pre_pages']==dict(cold=0,warm=32768)[label]):
                    raise ValueError('incomplete dose or residency')
        result['arms'][target]=dict(veto=data['veto'],trace=data['trace'],immutable=True,
            reader_sha256=sha256((path/('reader-'+target)).read_bytes()).hexdigest(),
            conditions=sorted(data['series']),order='NNNSSN')
    return result


if __name__=='__main__':
    runs=[reduce_run(Path(p)) for p in sys.argv[1:]]
    if len(runs)!=2 or runs[0]['arms']!=runs[1]['arms']:
        raise ValueError('builds disagree')
    print(json.dumps(runs,sort_keys=True,indent=2))
