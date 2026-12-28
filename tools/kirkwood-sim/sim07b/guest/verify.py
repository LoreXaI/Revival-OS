"""Public replay with single-fault mutations, no VM or physical device."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import runpy

reader = runpy.run_path(str(Path(__file__).with_name('reduce.py')))
validate = reader['validate']


def verify(doc):
    validate(doc)
    changes = [
        ('plan', 'lead_s', 1),
        ('runs', 1, 'pre', 'md', 'status', 0, 'check'),
        ('runs', 1, 'before', 'md', 'speed_max', '8192 (system)'),
        ('runs', 1, 'after', 'md', 'speed_max', '16384 (local)'),
        ('runs', 2, 'after', 'md', 'status', 2, '1'),
        ('runs', 2, 'restore', 'md', 'speed_max', '32768 (local)'),
        ('runs', 3, 'restore', 'md', 'status', 3, '1'),
        ('runs', 3, 'after', 'md', 'sdc_stat', 2, 0),
        ('runs', 4, 'after', 'md', 'cpu_ticks', 0, 0),
        ('runs', 0, 'get', 'digest', 'invalid'),
        ('runs', 0, 'single_tree', False),
        ('runs', 2, 'rows', 2, 'length', 100),
        ('ram', 2, 'device', doc['source']['ram'][0]['device']),
        ('ram', 6, 'memory_KiB', 'SwapTotal', 1024),
        ('release', 'restored', False),
    ]
    for *path, key, new in changes:
        change = deepcopy(doc['source'])
        node = change
        for field in path:
            node = node[field]
        node[key] = new
        try:
            reader['calculate'](change)
        except ValueError:
            continue
        raise AssertionError((path, key))
    return len(changes)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    count = verify(json.loads(parser.parse_args().source.read_text()))
    print(f'B05 replay OK, {count} negative controls rejected')
