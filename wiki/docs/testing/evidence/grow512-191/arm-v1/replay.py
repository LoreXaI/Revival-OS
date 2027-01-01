"""Public replay of selected kernel and ARM926 observations."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent

def read(name):
    return json.loads((here / name).read_bytes())

def require(test):
    if not test:
        raise ValueError('inconsistent aggregate')

for file, digest in read('manifest.json')['attachments'].items():
    require(hashlib.sha256((here/file).read_bytes()).hexdigest() == digest)
k, data = read('kit.json'), read('guest.json')
require(k['changed_objects'] == ['mm/fadvise.o', 'mm/readahead.o'])
require(k['p1'] == k['return_p1'] == read('../../smart-final-01/rc2-v1/g13.json')['p1'])
require(k['rootfs_identical'] and not k['usb_write'])
for key in ('ref', 'trial', 'stress', 'severe'):
    require(data[key]['boot']['root_md'] == k['p1'])
    for row in data[key]['doses']:
        if row['case'].endswith('270336 128'):
            print(key, row['case'].split()[0], sum(row['reads']), 'reads,',
                  (sum(row['sectors512']) - 264*2048)/2, 'extra KiB')
        for s in row['resident_pages']:
            print(key, s)
    counters = {}
    for pair in data[key]['pressure']:
        name, val = pair.split()
        counters.setdefault(name, []).append(int(val))
    for name, (before, after) in counters.items():
        print(key, name, after - before)
