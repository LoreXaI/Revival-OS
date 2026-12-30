"""Reproduce the receipt and generated wrappers; never run the guest."""

import json
from pathlib import Path
import sys
import tempfile

import recipe
from reduce import CASES, report, require


def verify(root, receipt):
    actual = report(root)
    require(json.dumps(actual, indent=2, sort_keys=True) + "\n" == receipt.read_text(), 'receipt')
    with tempfile.TemporaryDirectory() as work:
        for name, (_, side, write, badread) in CASES.items():
            dest = Path(work)/name
            recipe.generate(dest, side, 'rw', write)
            for item in ('read.c', 'retry.py', 'retry.sh'):
                data = (dest/item).read_bytes()
                if item == 'retry.sh' and write and not badread:
                    # g10 predates the in-array, bad-range read added in g11.
                    a = data.index(b'# Validate ordinary reads even when')
                    b = data.index(b'mdadm --manage', a)
                    data = data[:a] + data[b:]
                require(data == (root/name/'recipe'/item).read_bytes(), name+' '+item)
    print('PASS', len(CASES), 'recipes,', len(actual['rejected_mutations']), 'mutations rejected')


if __name__ == '__main__':
    verify(*map(Path, sys.argv[1:]))
