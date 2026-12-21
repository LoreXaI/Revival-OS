"""Cross-check archived counters and the separate prospective design. No scoring."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

from . import app_v2


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def verify(folder):
    for name, digest in read(folder/'manifest.json')['attachments'].items():
        check(hashlib.sha256((folder/name).read_bytes()).hexdigest() == digest, name)
    perf = read(folder/'perf-result.json')
    old = read(folder.parent/'read-pairs-v1/input.json')['rows']
    prior = read(folder.parent/'standby-split-v1/coexist.json')
    collector = read(folder/'collector.json')
    points = collector['points_start_end_duration_ns_http']
    check([x[:2] for x in points] == prior['on']['dashboard_ns']
          and all(b-a == t and status == 200 for a,b,t,status in points), 'collector')
    check(len(points) == 5 and max(p[2] for p in points) == prior['on']['dashboard_p95_ns'],
          'p95')
    case = perf['reference']
    check(case['issues'] == ['tcp_retrans'] and not case['completed_pairs']
          and not case['fit_allowed'], 'v1 closure')
    t = case['client_end_ns']
    check(sorted(range(1,8), key=lambda i:t['recv'][i-1]) == case['callback_order']
          and t['sink'] == sorted(t['sink']), 'order')
    flows = perf['flows']
    bilateral = read(folder/'audit.json')['both']
    check(len({r['trace_sha256'] for r in flows}) == len(flows) == 28, 'duplicate')
    for role in ('nas','pc'):
        for k, expected in bilateral[role].items():
            check(sum(r[role][k] for r in flows) == expected, role + ' ' + k)
    cross = [[0,0],[0,0]]
    for r in flows:
        cross[int(r['nas']['total_retrans'] > 0)][int(r['pc']['rcv_ooopack'] > 0)] += 1
        check(r['nas']['total_retrans']*1448 == r['nas']['bytes_retrans'], r['id'])
    check(cross == bilateral['nas_retx_by_pc_ooo'], 'contingency')
    history = {r['hashes']['csv']:r for r in old if r['pc_delta'] is not None}
    check(set(history) == {r['trace_sha256'] for r in flows[:-3]}, 'intersection')
    for r in flows[:-3]:
        for role in ('nas','pc'):
            check([r[role][k] for k in ('total_retrans','bytes_retrans')]
                  == history[r['trace_sha256']][role+'_delta'], role)
    totals = read(folder/'audit.json')['all']
    origins = [r['nas_delta'] for r in old] + [
        [r['nas']['total_retrans'],r['nas']['bytes_retrans']] for r in flows[-3:]]
    check(len(origins) == totals['n'] == 36 and
          sum(n > 0 for n,_ in origins) == totals['nas_retx_positive'] and
          list(map(sum,zip(*origins))) == [totals['nas'][k] for k in
                                          ('total_retrans','bytes_retrans')], 'all')
    for r,key in zip(flows[-3:],('off','on','reference')):
        for side in ('nas','pc'):
            delta = (case['tcp_delta'][side] if key=='reference'
                     else prior[key]['tx'][side]['delta'])
            check(all(delta[k]==v for k,v in r[side].items()), key + side)
    delta = read(folder/'coverage.json')
    check(Counter(r['status'] for r in delta['objectives']) == delta['status_counts']
          and len({r['id'] for r in delta['objectives']}) == 38, 'register')
    design = read(folder/'app-v2.json')
    v1 = folder.parent/'standby-split-v1/perf.json'
    check(hashlib.sha256(v1.read_bytes()).hexdigest() == design['prior_plan'], 'v1')
    check(hashlib.sha256(Path(app_v2.__file__).read_bytes()).hexdigest() == design['reducer'],
          'use the reducer at the publication commit')
    for k in ('limits','conditions','builds','pilots'):
        check(design[k]==read(v1)[k],k)
    for r,spec in zip(design['schedule'],app_v2.schedule(),strict=True):
        check(all(r[k]==v for k,v in spec.items()), 'schedule')
    return dict(gets=len(origins),both=len(flows),nas_retx_pc_ooo=cross,
                inversion_ns=t['recv'][0]-t['recv'][1],positions=len(design['schedule']))


if __name__ == '__main__':
    print(json.dumps(verify(Path(sys.argv[1]))))
