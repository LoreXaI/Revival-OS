"""Independent checks for deterministic ARM volumes and descriptive CPU series."""
import json
from pathlib import Path
from statistics import median
import sys


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_clock(row):
    ns = row['cpu_ns']
    require(len(ns) == 6 and all(type(t) is int and t > 0 for t in ns), 'CPU replicates')
    mid = median(ns)
    require(row['median_ns'] == mid and row['mad_ns'] ==
            median(abs(t - mid) for t in ns), 'CPU statistics')


def check(matrix, micro, volume):
    for doc, schema in zip((matrix, micro, volume),
                           ('f25-arm-roundtrip-v1', 'f25-shim-v1', 'f25-synthetic-volume-v2')):
        require(doc['schema'] == schema and doc['physical'] is False
                and doc['fit_allowed'] is False, 'scope')
    capacities = (4096, 16384, 32768, 65536)
    require(micro['iterations'] == 16384 and
            [(r['capacity'], r['mode']) for r in micro['rows']] ==
            [(n, m) for n in capacities for m in range(-1, 7)], 'micro design')
    for row in micro['rows']:
        check_clock(row)
    require((volume['ports'], volume['poll_capacity_each'], volume['polls_each'],
             volume['seen_each']) == (2, 32768, 28382, 143051), 'volume')
    for doc, sizes, field in ((matrix, capacities, 'capacity'),
                              (volume, (32768, 65536, 131072, 262144), 'records_per_port')):
        require([(row[field], row['circular']) for row in doc['cases']] ==
                [(n, wrap) for n in sizes for wrap in (False, True)], 'matrix design')
        for row in doc['cases']:
            n = row[field]
            require([b['port'] for b in row['banks']] == [0, 1], 'port order')
            if doc is volume:
                check_clock(row)
            for i, b in enumerate(row['banks']):
                if doc is matrix:
                    require(row['live_end_B'] == 0 and row['peak_record_B'] == n*432,
                            'allocator')
                    require((b['poll_B'], b['event_B'], b['polls_lost'], b['events_lost'],
                             b['pairs']) == (184*n, 32*n, 13, (n+13)*5+34-2*i-n,
                                             int(row['circular'] and i == 0)), 'wrap')
                else:
                    require(b['lost'] == max(0, 143051-n), 'event loss')
                    require(0 <= b['pairs'] <= 272 and
                            (b['lost'] > 0 or b['pairs'] == 272), 'request pairs')
    linear, ring = volume['cases'][-2:]
    require(linear['banks'] == ring['banks'], 'non-overflowing retention')


if __name__ == '__main__':
    root = Path(sys.argv[1])
    check(*(json.loads((root / (stem + '.json')).read_bytes())
            for stem in ('matrix', 'micro', 'volume')))
    print('PASS 8 round trips, 192 CPU measurements and 48 two-port runs')
