"""Exercise the published replay and its vetoes without launching the bench."""
from copy import deepcopy
import json
from pathlib import Path
import sys

if __package__:
    from .reduce import calculate, require
else:
    from reduce import calculate, require


def verify(doc):
    source = doc['source']
    require(calculate(source) == doc['windows'])
    for pos, path, value in [
        (2, ['after', 'md', 'status', 1], '65536 / 1048448'),
        (2, ['before', 'md', 'status', 2], '1'),
        (3, ['restore', 'md', 'status', 3], '1'),
        (0, ['rows', 2, 'length'], 1),
        (1, ['rows', 3, 'event'], 'submit'),
        (1, ['get', 'setting'], 8388608),
        (2, ['rows', 4, 'file_bytes'], 1),
        (4, ['get', 'digest'], '0'*64),
        (4, ['single_tree'], False),
    ]:
        changed = deepcopy(source)
        target = changed['runs'][pos]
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
    print('B03 replay and 9 negative controls passed')
