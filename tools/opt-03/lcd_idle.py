# SPDX-License-Identifier: GPL-2.0
"""Paired passive S7 windows. Compare whole monitor families, not only wakes."""
import argparse
import json
from pathlib import Path

import idle
from idle import family, check


def sample(record):
    blob = family.physical.restore(record)
    header, rows = family.trace.unpack(blob)
    root = record['tasks']['lcd']
    check(root > 0 and header['mode'] == 0 and header['mask'] == 64, 'passive S7')
    check(20_000_000_000 <= header['end']-header['start'] < 21_000_000_000, 'duration')
    check(not any((e == 3 and a[0] == root) or
                  (e == 1 and p == root and a[2] == idle.DEAD)
                  for _, p, _, e, a in rows), 'changed owner')
    members, _, _, vectors = family.tree(rows, root)
    runs = idle.schedule(rows)
    def cost(group):
        spans = [(a, b) for a, b, p in runs if p in group]
        return dict(**idle.residual(spans, vectors), spans=len(spans))
    wakes = idle.wakes(blob, root)
    # A reconciliation deadline at a whole second can be preceded by an
    # arbitrary event. This bin only counts actual successive 1 s intervals.
    return dict(sha256=record['sha256'], duration_ns=header['end']-header['start'],
                events=header['count'], wakes=wakes['wakes'], near_310=wakes['near_310'],
                near_1000=sum(abs(x-10**9) <= 12_000_000 for x in wakes['intervals_ns']),
                births=len(members)-1, monitor=cost({root}), family=cost(members))


def replay(data):
    cases = ('reopen300', 'event')
    check(set(data) == set(cases) and all(len(data[k]) == 2 for k in cases), 'paired windows')
    check(len({x['sha256'] for v in data.values() for x in v}) == 4, 'duplicate')
    return {k: [sample(record) for record in data[k]] for k in cases}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    print(json.dumps(replay(json.loads(parser.parse_args().source.read_bytes())), indent=2, sort_keys=True))
