# SPDX-License-Identifier: GPL-3.0-or-later
"""Read private reports in working directory, output anonymous dataset only."""
from pathlib import Path
import csv, hashlib, json

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

result = {}
for v in ('REF','CTR','REG','U1','U4','U8'):
    f=Path(v)
    sample=dict(sha256={p.name:digest(p) for p in (f/'tx.so',f/'exports.txt',f/'check.log',f/'check.csv',f/'format.h')},
                suite=(f/'check.log').read_text().strip(),
                layout=(f/'layout.csv').read_text().strip(),
                count=(f/'count.csv').read_text().strip(),
                tx=[])
    for order in (1,2):
        sample['tx'].append([list(map(int,r.values())) for r in csv.DictReader((f/f'tx49-{order}.csv').read_text().splitlines())])
    result[v]=sample
print(json.dumps(dict(samples=result, fill=list(csv.DictReader(Path('timing.csv').read_text().splitlines()))),sort_keys=True, separators=(',',':')))
