# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the unchanged standby assertions on the exact legacy view of SD1."""
from collections import Counter
from pathlib import Path
import sys

from decode import decode

counts = Counter()


def legacy(raw):
    if b' fail=storage,' not in raw:
        return raw
    assert raw.count(b'\n') == 1 and raw.endswith(b'\n')
    body = raw[:-1]
    seq = int(body.partition(b' fail=')[0].split()[-1])
    event = decode(body, seq)
    assert event['monotonic_ns'] and not event['admitted']
    counts[event['first']['code']] += 1
    return body.partition(b' sd1=')[0] + b'\n'


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) < 3:
        raise SystemExit('usage: regression.py TREE [EMU OPTIONS] FIXTURE')
    script = Path(sys.argv.pop(1)).resolve() / 'health/check_health.py'
    sys.path.insert(0, str(script.parent))
    code = script.read_text()
    # Restrict timestamp edits in expected output to the data field.
    # A random fixture path can also yield 3200/3205 in the identity hash.
    for old, new in [("ok(1).replace(b'3205',b'2880').replace(b'3200',b'2880')",
                      "ok(1).replace(b',3205,30 81,3200 ',b',2880,30 81,2880 ')"),
                     ("ok(2).replace(b'3205',b'3206')",
                      "ok(2).replace(b',3205,30 ',b',3206,30 ')"),
                     ('q.stdout,q.stderr)==', 'legacy(q.stdout),q.stderr)=='),
                     ('reply==second', 'legacy(reply)==second')]:
        assert code.count(old) == 1
        code = code.replace(old, new)
    exec(compile(code, str(script), 'exec'), dict(__file__=str(script), legacy=legacy))
    assert counts
    print('Storage refusals decoded:', sum(counts.values()), 'distinct predicates:', len(counts))
