"""Aggregate deterministic capacity checks and descriptive ARM user timings."""
import csv
import json
from pathlib import Path
from statistics import median
import sys

caps = (4096, 16384, 32768, 65536)
samples = {}
for path in ('control.csv', 'enabled.csv'):
    with open(path, newline='') as fp:
        for i, cap, mode, ns, ticks, checksum in (map(int, row) for row in csv.reader(fp)):
            if path == 'control.csv':
                assert mode == 0
                mode = -1
            key = i, cap, mode
            assert key not in samples and checksum == 12533760 and ns > 0
            assert ticks == {-1:0, 0:0, 1:1280, 2:81920, 3:147456, 4:229376, 5:4820, 6:0}[mode]
            samples[key] = ns
assert len(samples) == 192
rows = []
for cap in caps:
    for mode in range(-1,7):
        times = [samples[i, cap, mode] for i in range(6)]
        mid = median(times)
        rows.append(dict(mode=mode, capacity=cap, cpu_ns=times, median_ns=mid,
                         mad_ns=median(abs(t-mid) for t in times)))
Path('micro.json').write_text(json.dumps(dict(schema='f25-shim-v1', iterations=16384,
    fit_allowed=False, physical=False, clock='QEMU user CLOCK_PROCESS_CPUTIME_ID',
    rows=rows), sort_keys=True, indent=2)+'\n')
cases = []
for n in caps:
    for wrap in (0,1):
        a,b = (Path(sys.argv[1])/f'{n}-{wrap}.txt').read_text().splitlines()
        assert a == f'PASS {n} {wrap} {n*432} 0'
        cases.append(dict(capacity=n, circular=bool(wrap), live_end_B=0,
                          peak_record_B=n*432, banks=json.loads(b)))
Path('matrix.json').write_text(json.dumps(dict(schema='f25-arm-roundtrip-v1', cases=cases,
    physical=False, fit_allowed=False),sort_keys=True,indent=2)+'\n')
