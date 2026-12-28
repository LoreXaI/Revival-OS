"""Replay B04 independently and challenge each RAM guard."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import sys

module = runpy.run_path(str(Path(__file__).with_name('reduce.py')))
calculate, require = module['calculate'], module['require']


def verify(doc):
    source = doc['source']
    require(calculate(source) == doc['windows'])
    for pos, path, value in [
        (2, ['memory_KiB', 'SwapTotal'], 1),
        (4, ['memory_KiB', 'MemAvailable'], 0),
        (3, ['rights', 2], 755),
        (7, ['device'], source['ram'][7]['parent']),
        (8, ['files', 0, 0], source['ram'][8]['parent']),
        (10, ['files', 0, 1], 0),
        (-1, ['stage'], 'mounted'),
        (-1, ['device'], source['ram'][1]['device']),
    ]:
        changed = deepcopy(source)
        target = changed['ram'][pos]
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        try:
            calculate(changed)
        except ValueError:
            continue
        raise AssertionError((pos, path))


if __name__ == '__main__':
    verify(json.loads(Path(sys.argv[1]).read_text()))
    print('B04 replay and 8 negative controls passed')
