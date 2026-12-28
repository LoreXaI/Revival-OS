"""Run an offline service case or replay the versioned SIM-07 results."""
import argparse
from hashlib import sha256
import json

from . import check, history, matrix, network, offered, score, storage, tcp
from .model import Case, simulate


def encode(obj):
    return json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + '\n'


def tables():
    return {
        'predictions.json': {name: score.frozen(name) for name in score.PINS} | {'check':check.frozen(), 'ram':check.frozen(True)},
        'anchors.json': dict(network=network.history(), memory=storage.historical_controls(),
                             network_inputs=network.PINS, fit_allowed=False),
        'history.json': history.report(),
        'tcp.json': tcp.report(),
        'score.json': score.report() | {'transfer_ext4':check.report(score.PUBLIC),
                                         'tmpfs_guest':check.report(score.PUBLIC, True)}
    }


def verify(jobs):
    base = score.PUBLIC
    inventory = json.loads((base/'manifest.json').read_bytes())['attachments']
    for name, digest in inventory.items():
        if sha256((base/name).read_bytes()).hexdigest() != digest:
            raise ValueError(f'changed evidence {name}')
    rebuilt = tables()
    rebuilt['matrix.json'] = matrix.run(jobs)
    rebuilt['offered.json'] = offered.run(jobs)
    for name, obj in rebuilt.items():
        if encode(obj).encode() != (base/name).read_bytes():
            raise ValueError(f'derivation mismatch {name}')
    print(f"OK SIM-07, {len(inventory)} inputs and outputs, {len(rebuilt)} regenerated tables")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--case', type=json.loads, help='JSON object with Case options')
    mode.add_argument('--verify', action='store_true')
    parser.add_argument('--jobs', type=int, default=1, help='parallelism for the verification sweep')
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('positive jobs required')
    if args.verify:
        verify(args.jobs)
    else:
        if not isinstance(args.case, dict):
            parser.error('case must be an object')
        print(encode(simulate(Case(**args.case), detail=True)), end='')


if __name__ == '__main__':
    main()
