"""Check the frozen replay, then falsify one observation at a time."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import reduce


def test(path):
    data = json.loads((path/'observations.json').read_bytes())
    reduce.check(reduce.replay(data)==json.loads((path/'results.json').read_bytes()),'replay')
    for run, needle, replacement in (
        ('fault2','RXTEST retry=1','RXTEST retry=0'),
        ('fault2','RXTEST zero=1','RXTEST zero=0'),
        ('guard1','EXT4-REMOUNTED',''),
        ('guard1','COMMIT: 2 2','COMMIT: 2 3'),
        ('pair1','WRITE: 130 130','WRITE: 130 131'),
        ('mixed1','STATS 4096 4032','STATS 4096 4031'),
        ('short1','PROBE verify','PROBE lost'),
        ('error/private/v2','OP odd 65539','OP odd 65538'),
        ('error/private/v3','OP fs -1 28 -2 0 0 0 0 0','OP fs -1 28 -2 0 0 0 -1 28'),
        ('error/private/v3','65540 136 0 113','65540 136 57 113'),
    ):
        altered = deepcopy(data)
        records = altered['boots'][run]['records']
        i = next(i for i,v in enumerate(records) if needle in v)
        records[i] = records[i].replace(needle,replacement)
        try:
            reduce.replay(altered)
        except ValueError:
            continue
        raise ValueError(('accepted',run,needle))
    print('PASS replay and 10 negative controls')


if __name__ == '__main__':
    test(Path(sys.argv[1]))
