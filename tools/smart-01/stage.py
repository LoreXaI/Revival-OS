"""Private, offline three-file review set. No activation or device access."""
import hashlib
import json
from pathlib import Path
import os
import sys

from arm import here, p1


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def stage(guest, out):
    ref = here.parents[1]/'wiki/docs/testing/evidence/smart-01/unified-v1/pins.json'
    pins = json.loads(ref.read_bytes())
    require(json.loads((guest/'pins.json').read_bytes()) == pins, 'wrong guest')
    paths = {'/usr/libexec/revival/health-compat.sh': 0o644,
             '/usr/sbin/revival-storage-maintenance': 0o755,
             '/usr/sbin/revival-storage-health': 0o755}
    require(set(pins) == set(paths), 'allowlist')
    raw = (guest/'run/console').read_bytes()
    receipt = json.loads((guest/'run/end.json').read_bytes())
    require(digest(raw) == receipt['console'] and b'SMART01-PASS' in raw and b'FINISH rc=0' in raw, 'guest')
    payload = {}
    for location, (old, new) in pins.items():
        name = Path(location).name
        for direction, prefix, pin in [('return','ref-',old), ('trial','',new)]:
            f = guest/'test'/(prefix+name)
            require(f.is_file() and not f.is_symlink() and digest(f.read_bytes())==pin, name)
            payload[direction,location] = f.read_bytes()
    out.mkdir(mode=0o700, exist_ok=False)
    for (direction, location), blob in payload.items():
        path = out/direction/Path(location).name
        path.parent.mkdir(mode=0o700,exist_ok=True)
        path.write_bytes(blob)
        path.chmod(paths[location])
        require(path.read_bytes()==blob and (path.stat().st_mode & 0o777)==paths[location], 'copy')
    # Kill after each overlay in either order. Remove in reverse, never overwrite
    # a third image. This models identity checks, not kernel mount semantics.
    from itertools import permutations
    cuts = 0
    for order in permutations(paths):
        for depth in range(4):
            visible = {k:pins[k][0] for k in paths}
            for k in order[:depth]:
                visible[k] = digest(payload['trial',k])
            for k in reversed(order[:depth]):
                require(visible[k]==pins[k][1], 'unexpected owner')
                visible[k] = digest(payload['return',k])
            require(all(visible[k]==pins[k][0] for k in paths), 'return')
            cuts += 1
    manifest = dict(p1=p1, order='reference, trial', pins=pins, rollback_model_cuts=cuts,
                    admission=False, scope='offline file identities only')
    (out/'review.json').write_text(json.dumps(manifest, indent=2, sort_keys=True)+'\n')
    print('PASS 3 pairs, 24 synthetic cuts, no live authorization')


if __name__ == '__main__':
    os.umask(0o077)
    stage(*map(Path,sys.argv[1:]))
