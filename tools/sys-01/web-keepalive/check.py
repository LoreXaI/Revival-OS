"""Verify recorded QEMU and Firefox results without opening connections."""
from hashlib import sha256
from pathlib import Path
import json
import sys

from variant import render, PROFILES


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify(path):
    def data(name):
        return json.loads((path/name).read_bytes())
    for item,digest in data('manifest.json')['attachments'].items():
        check(sha256((path/item).read_bytes()).hexdigest()==digest, item)
    base = Path(__file__).resolve().parents[3]
    src = (base/'buildroot/package/revival-lan-observer/lighttpd.conf').read_bytes()
    for profile, (requests, idle, scoped) in PROFILES.items():
        dest = render(src, profile)
        check(dest.count(b'server.max-connections = 8\n') == 1, 'slots')
        limits = dest.split(b'$HTTP["url"] == "/api/telemetry" {\n')
        check(len(limits)==2 and b'server.max-keep-alive-requests = %d\n'%requests in limits[0], profile)
        for part, expected in zip(limits,[idle,scoped]):
            actual = [int(line.split(b'=')[1]) for line in part.splitlines()
                      if line.strip().startswith(b'server.max-keep-alive-idle')]
            check(actual==([] if expected is None else [expected]), profile)
        check(sha256(dest).hexdigest()==data('templates.json')[profile], profile)
    cold = data('collector-arm.json')
    check([x['connections'] for x in cold['cold']]==[1]*5, 'cold opens')
    check([x['connections'] for x in cold['one_process']]==[1,0,0,0,0,0,1,0], 'persistent')
    check(all(p['http']==200 for p in cold['cold']+cold['one_process']), 'HTTP status')
    for p in cold['tls_events_per_process'][:5]:
        check(p['tls_active']==p['server_hello']==p['client_hello']==p['cert_messages']==1, 'TLS')
    memory = data('memory.json')
    tests = data('limits.json')['profiles']
    for series in memory['series']:
        cap = series['cap']
        test = tests[str(cap)]
        expected = list(range(1,133,cap+1))
        check(test['new_tcp_at']==expected and series['opens']==len(expected)
              and test['requests']==series['ok']==132, 'requests')
        check(test['tls_resumed']==0, 'resumed')
        seq = {v['stage']:v for v in memory['samples'] if v['cap']==cap}
        check([seq[k]['est'] for k in ('after_132','eight','closed')]==[0,8,0], 'sockets')
        check([seq[k]['fd'] for k in ('after_132','eight','closed')]==[8,16,8], 'descriptors')
        check(all(v['VmRSS']==v['rss'] for v in seq.values()), 'ARM rss')
        print(cap, len(expected), 'ARM delta PSS KiB', seq['eight']['pss']-seq['after_132']['pss'])
    for filename in ('browser-arm.json','browser128.json'):
        cases = data(filename)['cases']
        check(len(cases)==6, 'Firefox')
        for c in cases:
            ids = c['established_local_ids']
            check(14950<=c['interval_ms']<=15050 and c['get'][1][-1]=='http/1.1', 'interval')
            live = set(ids[0]).intersection(*ids[1:])
            check(bool(live)==(c['second_connect_ms']==0), 'browser continuity')
    for filename in ('slots.json','profiles128.json'):
        for name, result in data(filename)['profiles'].items():
            for case, values in result.items():
                points = values['open_from_first_eight']
                check(points['0']==list(range(8)), 'eight sockets')
                clients=values['clients']
                check(len(clients)==9 and clients[8][0]['new_tcp'], 'ninth connection')
                for i,c in enumerate(clients):
                    if len(c)>1:
                        check(i in points['15'] and not c[1]['new_tcp'], 'reuse')
                print(name, case, len(points['15']), clients[8][0]['connect_tls_ms'])


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
