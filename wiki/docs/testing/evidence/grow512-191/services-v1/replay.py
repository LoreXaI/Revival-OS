"""Recompute the local comparison from the published, anonymised counters."""
from pathlib import Path
import math
import json
from statistics import mean

root = Path(__file__).resolve().parent
load = lambda f: json.loads((root / f).read_text())
orders = load('../../raid1-read-03/physical-v1/local.json')[1:3]
ref = [x for lot in orders for x in lot['rows'] if x['mode'] == 0]
assert len(ref) == 4 and all((x['md_KiB'], x['MiB'], x['request_KiB']) == (128, 264, 128) for x in ref)
req = mean(sum(m[0] for m in r['members'].values()) for r in ref)
cpu = mean(r['read_cpu_ms_MiB'] for r in ref)
results = []
for r in load('local.json'):
    n = r['bytes_B'] / 2**20
    steps = r['step_ns']
    assert len(steps) == int(n) and sum(steps) + r['tail_ns'] == r['elapsed_ns']
    assert r['pre_pages'] == 0 and r['offset_B'] == 2**30
    assert r['maint'] == ['idle'] * 3 and not any(r['nfsd_io'])
    members = [r['blocks'][name] for name in ('rd0', 'rd1')]
    assert all(m[4] == m[6] == 0 for m in members)
    extra = sum(m[2] for m in members) / 2 - n * 1024
    assert extra == r['post_pages'] * 4 - n * 1024
    results.append(dict(test=r['test'], MiB=n, extra_KiB=extra,
        requests=sum(m[0] for m in members), IRQ=r['irq'],
        CPU_ms_MiB=r['cpu_ns'] / 1e6 / n,
        busy_ms_MiB=10 * sum(r['cpu'][i] for i in [0,1,2,5,6,7]) / n,
        first_ms=steps[0] / 1e6, total_MiB_s=n * 1e9 / r['elapsed_ns'],
        sustained_MiB_s=(n-1) * 1e9 / (r['elapsed_ns']-steps[0]),
        p99_ms=sorted(steps[1:])[math.ceil(.99 * (len(steps)-1))-1] / 1e6))
long = [r for r in results if r['MiB'] == 264]
assert len(long) == 2
gain_req = 1 - mean(x['requests'] for x in long) / req
gain_cpu = 1 - mean(x['CPU_ms_MiB'] for x in long) / cpu
print(json.dumps(dict(rows=results, ref_requests=req, ref_cpu_ms_MiB=cpu,
    requests_saved_pct=100*gain_req, CPU_saved_pct=100*gain_cpu,
    local_thresholds_met=gain_req >= .5 and gain_cpu >= .1), indent=2))
for r in load("nfs.json"):
    if not r.get("verified"):
        print(r['test'], "server only")
        continue
    size = 264 + int(r['mode']=='tandem')
    assert r['client_B'] == size * 2**20
    assert r['server_B'] == [r['client_B'] + 131072, 0]
    assert r['server_reads'] == r['read']['operations'] + 1
    assert not any(r['client_cache']) and r['maint'] == ['idle'] * 2
    t = r['delivery_ns']
    assert len(t) == 264
    steps = [b-a for a,b in zip(t,t[1:])]
    assert min(steps)>0
    print(r['test'], dict(first_ms=t[0]/1e6, total_MiB_s=264e9/t[-1],
         sustained_MiB_s=263e9/(t[-1]-t[0]), p99_ms=sorted(steps)[260]/1e6,
         max_ms=max(steps)/1e6, tail_MiB_s=147e9/(t[-1]-t[116]),
         requests=sum(m[0] for m in r['members'].values()),
         secondary_ms=r.get('secondary_ns',0)/1e6,listing_ms=r.get('listing_ns',0)/1e6))
    if r['mode']=='mixed':
        assert max(steps) == steps[6]
        end_pause = t[7]
        end_read = t[-1]
for name, data in load("http.json").items():
    rows = data['rows']
    assert [r['status'] for r in rows] == [200] + [206]*(len(rows)-1)
    sizes = [1024,128,128,128,64,192] if name=='http' else [1024,128]
    assert [r['received_B'] for r in rows] == [size*1024 for size in sizes]
    assert all(r['sha256_match'] for r in rows)
    if name == 'http-mixed':
        assert all(end_pause < r['offset_ns'] < r['offset_ns'] + r['elapsed_ns'] < end_read for r in rows)
    print(name, "verified", len(rows))
end = load('standby.json')
assert end['initial'] == ['spinning'] * 2 and end['standby'] and end['passive']
assert end['uptime_end'] - end['uptime_start'] >= end['native_timer_minutes'] * 60
assert len(end['members']) == 2
for disk in end['members']:
    assert disk['state'] == 'standby'
    assert disk['observed_wake_delta'] == disk['read_sectors'] == disk['write_sectors'] == 0
print('Standby verified on both members')
