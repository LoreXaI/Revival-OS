"""Run the historical 12 disposable storage cases with the guest UTS."""
import argparse
import hashlib
from pathlib import Path
import runpy
import os

if __name__ == '__main__':
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('fixture', type=Path)
    cli.add_argument('lab', type=Path)
    cli.add_argument('build', type=Path)
    args = cli.parse_args()
    args.profile = 'OFF'
    if hashlib.sha256(args.fixture.read_bytes()).hexdigest() != '8c4df9b1aaa89219d89584addc937c793127d797ab72d36ba663a90de5ba3526':
        raise ValueError('historical fixture')
    base = runpy.run_path(str(args.fixture))
    base['run_guest'].__globals__['REL'] = '6.12.119'
    for case in base['CASES']:
        base['run'](args, args.lab, case)
