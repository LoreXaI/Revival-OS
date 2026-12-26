# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline fault cuts for the unchanged active-3 synthetic health reader.

The publisher is a model. Each cut is a fresh fixture, never a service mount.
Run this module only with the archived synthetic binaries and support files.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from ..gro import require

OLD = (3172, 2972)
NEW = (3205, 3205)


def scenarios():
    """State visible at an interruption. Neither marker may be ignored."""
    old, new = OLD[1], NEW[1]
    return {
        'before': (OLD, old, old, None, False),
        'role0_first': (OLD, new, old, None, False),
        'role1_first': (OLD, old, new, None, False),
        'both_first': (OLD, new, new, None, False),
        'input_first': (NEW, old, old, None, False),
        'visible_bad': (OLD, new, old, None, True),
        'pending_before_change': (OLD, old, old, 'pending', False),
        'pending_role0': (OLD, new, old, 'pending', False),
        'pending_both': (OLD, new, new, 'pending', False),
        'pending_published': (NEW, new, new, 'pending', False),
        'pending_bad': (NEW, new, new, 'pending', True),
        'overflow_published': (NEW, new, new, 'overflow', False),
        'bad_after_commit': (NEW, new, new, None, True),
        'after': (NEW, new, new, None, False),
    }


def exercise(archive, command):
    sys.path[:0] = [str(archive/p) for p in ('.','source/health','source/listener')]
    from fixture import args, create_health, locked
    from listener_fixture import create_listener
    from decode import decode

    def sample(publication, a, b, marker, bad, *, cached=False):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            create_listener(root)
            create_health(root)
            store = root/'run/revival-storage-health'
            prot = root/'run/revival-storage-protection'
            (prot/'status.json').write_bytes(b'{"schema":1,"mode":"normal","evaluated_generation":1001}')
            data = f'{publication[0]}\n'
            for i, stamp in enumerate((a,b)):
                data += f'{81+i} x spinning {publication[1]} 38 passed good x x\n'
                state = 'failed' if bad and i == 0 else 'passed'
                active = store/f'diagnostic-{i}'
                active.write_text(f'{81+i} {state} good {stamp} yes\n{{}}\n')
                if cached and stamp > publication[0]:
                    # Counterexample. A proposed fallback selects an older matching
                    # snapshot and hides the already present newer report.
                    active.rename(store/f'latest-{i}')
                    active.write_text(f'{81+i} passed good {publication[1]} yes\n{{}}\n')
            (store/'protection-input').write_text(data)
            if marker:
                (prot/marker).touch()
            with locked(root):
                r = subprocess.run(command+args(root), capture_output=True, timeout=5, input=b'1\n')
            if r.returncode == 0 and b' spinning=' in r.stdout:
                return 'coherent'
            require(r.returncode == 1 and b' sd1=' in r.stdout, 'unexpected fixture failure')
            return decode(r.stdout.rstrip(),1)['first']

    result = {key:sample(*args_) for key,args_ in scenarios().items()}
    result['stale_view_hides_bad'] = sample(*scenarios()['visible_bad'], cached=True)
    require(result['visible_bad']['code'] == 'DIAG_FW' and
            result['stale_view_hides_bad'] == 'coherent', 'counterexample drift')
    return result


if __name__ == '__main__':
    print(json.dumps(exercise(Path(sys.argv[1]).resolve(), sys.argv[2:]),sort_keys=True))
