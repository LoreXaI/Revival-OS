"""Reproduce the two descriptive standby summaries without deriving a paired estimate."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(d):
    require(d['fit_allowed'] is False and d['completed_pairs'] == 0, 'not a paired comparison')
    out = {}
    for key in ('off', 'on'):
        r = d[key]
        t = r['get_ns']
        edges = [0] + r['client_sink_end_ns']
        require(len(edges) == 8 and edges[-1] <= t, 'geometry')
        require(r['intervals_ns'] == [b-a for a, b in zip(edges, edges[1:])], 'intervals')
        requests = r['dashboard_ns']
        require(all(0 <= a < t and a < b for a, b in requests), 'dashboard selection')
        require(all(b <= a for (_, b), (a, _) in zip(requests, requests[1:])), 'overlap')
        cross = [[max(0, min(b, end)-max(a, start)) for a, b in requests]
                 for start, end in zip(edges, edges[1:])]
        require(cross == r['overlap_ns'] and sum(map(sum, cross)) == r['overlap_to_sink7_ns'],
                'client overlap')
        busy = r['cpu_ticks']
        active = sum(busy)-busy[3]-busy[4]
        require(active == r['busy_ticks'] and sum(r['worker_split_ticks'].values()) == r['worker_ticks'],
                'CPU counters')
        union = sum(min(t, b)-a for a, b in requests)
        require(union == r['overlap_get_ns'], 'clipping')
        nas = r['tx']['nas']
        delta = nas['delta']
        outstanding = delta['bytes_sent']-delta['bytes_retrans']-delta['bytes_acked']
        require(outstanding == nas['edges']['wqueue'][1]-nas['edges']['wqueue'][0], 'sender queue')
        require(r['processes_nas'] is None, 'no task attribution')
        out[key] = dict(delivery_ms=[round(x/1e6, 3) for x in r['intervals_ns']],
                        overlap_ms=[round(sum(x)/1e6, 3) for x in cross],
                        overlap_pct=round(100*union/t, 3), MiB_s=round(49e9/t, 4),
                        active_pct=round(100*active/sum(busy), 3),
                        retrans_per_MiB=round(delta['total_retrans']/49, 3),
                        unacked_B=outstanding)
    return out


if __name__ == '__main__':
    root = Path(sys.argv[1])
    doc = json.loads((root / 'manifest.json').read_bytes())
    for name in ('coexist.json', 'perf.json'):
        require(sha256((root/name).read_bytes()).hexdigest() == doc['attachments'][name], name)
    perf = json.loads((root/'perf.json').read_bytes())
    require(len(perf['limits']) == 8 and 'dashboard_p95_ns' not in perf['limits']
            and perf['limits'] == {k: v for k, v in perf['coexistence']['limits'].items()
                                  if k != 'dashboard_p95_ns'}, 'threshold drift')
    require(perf['coexistence']['required_for_promotion'] and not perf['dashboard_requests'],
            'protocol separation')
    require(''.join(s['arm'] for s in perf['schedule']) == 'A'*12+'ABDCBCADCDBADACB'+'AA', 'order')
    print(json.dumps(verify(json.loads((root/'coexist.json').read_bytes())), indent=2))
