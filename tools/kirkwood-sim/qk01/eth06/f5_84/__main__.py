# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only replay of ETH-06 F5 and separate review of an external receipt."""
import argparse
import json
from pathlib import Path
import sys

from . import core, ethernet, services
from .freeze import digest, pack, predict, review
from ..gro import require

ROOT = Path(__file__).resolve().parents[5] / 'wiki/docs/testing/evidence/eth06'
EDITION = 'f5-84-v1'


def outputs(root, rig):
    cpu = core.report(root)
    net = ethernet.report(root)
    return {'core.json': cpu, 'network.json': net, 'services.json': services.report(root),
            'forecast.json': predict(net['predictions'], cpu['f1'], rig)}


def replay(root):
    folder = root / EDITION
    manifest = json.loads((folder/'manifest.json').read_bytes())
    for name, pin in manifest['sources']['input_sha256'].items():
        require(digest((root/name).read_bytes()) == pin, 'changed input '+name)
    prep = json.loads((folder/'preparation.json').read_bytes())
    expected = outputs(root, prep['rig'])
    pins = manifest['attachments']
    require(set(pins) == set(expected) | {'preparation.json'}, 'inventory')
    for name, pin in pins.items():
        raw = (folder/name).read_bytes()
        require(digest(raw) == pin, 'changed artifact '+name)
        if name in expected:
            require(pack(expected[name]) == raw, 'replay drift '+name)
    return pins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest='cmd', required=True)
    cmd.add_parser('replay')
    check = cmd.add_parser('review')
    check.add_argument('--forecast-sha256', required=True)
    check.add_argument('--freeze-commit', required=True)
    check.add_argument('--receipt', type=Path, required=True)
    check.add_argument('--seen', type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == 'replay':
        result = replay(ROOT)
    else:
        seen = json.loads(args.seen.read_bytes())
        require(isinstance(seen, dict), 'explicit ledger required')
        result = review((ROOT/EDITION/'forecast.json').read_bytes(),
                        args.forecast_sha256, args.freeze_commit,
                        json.loads(args.receipt.read_bytes()), seen)
    sys.stdout.buffer.write(pack(result))


if __name__ == '__main__':
    main()
