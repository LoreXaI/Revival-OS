"""Recompute the admission evidence from the frozen physical-v1 rows."""
import hashlib
import json
from pathlib import Path
from statistics import mean

here = Path(__file__).resolve().parent
source = here / "../../raid1-read-03/physical-v1/local.json"
raw = source.read_bytes()
if hashlib.sha256(raw).hexdigest() != '9769817aff22b3e434d3463cda9f0f16122cc3394949737ef7292c33b26970cb':
    raise ValueError('READ-03 local.json')
lots = json.loads(raw)
groups = {0: [], 3: [], 8: []}
for lot, order in zip(lots[1:3], ([0, 3, 8, 0], [0, 8, 3, 0]), strict=True):
    rows = lot['rows']
    if [r['mode'] for r in rows] != order:
        raise ValueError('order')
    for r in rows:
        reads, _, sectors, *_ = r['members']['rd0']
        if (r['md_KiB'], r['MiB'], r['request_KiB']) != (128, 264, 128):
            raise ValueError('geometry')
        if any(r['members']['rd1']) or reads != r['sata7042'] or sectors - 264*2048 != r['extra_sectors']:
            raise ValueError('member totals')
        groups[r['mode']].append(dict(reads=reads, irq=r['sata7042'],
            extra_KiB=r['extra_sectors']/2, reader_ms_MiB=r['read_cpu_ms_MiB'],
            busy_ms_MiB=r['busy_ms_MiB'], first_ms=r['first_ms'],
            sustained_MiB_s=263/(r['elapsed_ns']/1e9-r['first_ms']/1000),
            full_MiB_s=r['MiB_s'], p99_ms=r['p99_ms']))
result = {}
for mode, rows in groups.items():
    metrics = {}
    for key in rows[0]:
        vals = [r[key] for r in rows]
        metrics[key] = dict(mean=mean(vals), low=min(vals), high=max(vals))
    result[str(mode)] = dict(n=len(rows), metrics=metrics)
result['reduction_pct'] = {k: 100*(1-result['3']['metrics'][k]['mean']/result['0']['metrics'][k]['mean'])
                           for k in ('reads','reader_ms_MiB','busy_ms_MiB')}
print(json.dumps(result, indent=2, sort_keys=True))
