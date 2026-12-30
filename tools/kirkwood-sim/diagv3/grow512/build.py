"""Re-use the sealed TX objects and the original RA recipe. All changes in a new tree."""
import argparse
from pathlib import Path
import subprocess as sp
import sys
import os

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
import sibling

DELTA = '586f32894ed55d4b1a07a68509fc96bb77b9199f97dbc055b4d8b767a50ecb05'
SOURCE = '3044a62d153066540ec0888c3f0d3ec6de8784b14d81b7b89be14ea4c21dad83'


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument('base', type=Path)
    p.add_argument('work', type=Path)
    p.add_argument('kind', choices=['guest', 'target', 'replica'])
    p.add_argument('--jobs', type=int, default=4)
    a = p.parse_args()
    a.patch = here.parent/'ra/ra.patch'
    a.rr = False
    orig = a.base.absolute()  # lexical prefix embedded in historical .cmd files
    root = a.work.resolve()/a.kind
    sibling.check(not root.exists() and not root.is_relative_to(orig.resolve()), 'isolated output')
    sibling.stage(a, orig, root)
    delta = here/'grow512.patch'
    sibling.check(sibling.digest(delta) == DELTA, 'delta')
    sp.run(['patch','-s','--batch','--fuzz=0','--forward','-p1','-i',delta],
           cwd=root/'src',check=True)
    sibling.check(sibling.digest(root/'src/mm/readahead.c') == SOURCE,'source')
    with (root/'recipe').open('a') as f:
        print(DELTA,file=f)
    sibling.build(a,orig,root)


if __name__ == '__main__':
    main()
