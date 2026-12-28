"""Reconstruct B03 QD, delivery and MD progress from anonymised rows."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

MIB = 1048576
ZERO = 'aad1a238b705cba837f47119f42a40f58d4271ebc33fff0be04eed37bc908c62'
ORDER = [(8, 'idle'), (1, 'idle'), (1, 'check'), (8, 'check'), (8, 'idle')]
IDLE = ['idle', 'none', '0', '0']


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def require(value):
    if not value:
        raise ValueError('incomplete or inconsistent B03 evidence')


def collect(folder):
    events = folder / 'b03.jsonl'
    records = iter(json.loads(x) for x in events.read_text().splitlines())

    def next_event(name):
        row = next(records)
        require(row['event'] == name)
        return row

    plan = folder / 'plan.json'
    require((folder/'run.rc').read_text().strip() == '0')
    source = dict(plan=json.loads(plan.read_text()), plan_sha256=sha(plan),
                  events_sha256=sha(events), run_sha256=sha(folder/'run.log'),
                  images=next_event('images'), disk=next_event('disk'),
                  guest=next_event('guest')['details'][1], prepared=next_event('prepared'),
                  runs=[])
    for index, (_, state) in enumerate(ORDER):
        server = next_event('server')
        before, after = next_event('before'), next_event('after')
        restore = next_event('restored') if state == 'check' else None
        edges, get = next_event('edges'), next_event('get')
        require(get['run'] == f'b03-{index}')
        trace = folder / get['run'] / 'trace.csv'
        tree = trace.parent / 'read-tree.csv'
        require(sha(trace) == get['trace'] and sha(tree) == get['tree'])
        with tree.open() as f:
            trees = list(csv.DictReader(f))
        require(len({x['tree_id'] for x in trees}) == 1 and int(trees[0]['tree_id']) > 0)
        with trace.open() as f:
            rows = [{k: v if k == 'event' else int(v) for k, v in x.items()}
                    for x in csv.DictReader(f)]
        submits = [r for r in rows if r['event'] == 'submit']
        require(len(trees) == len(submits))
        for t, r in zip(trees, submits):
            require(all(int(t[k]) == r[k] for k in ('seq', 'offset', 'length')))
        origin = rows[0]['start_ns']
        for row in rows:
            for field in ('start_ns', 'end_ns', 'stat_ns'):
                row[field] -= origin
        for edge in (before, after, restore):
            if edge:
                for field in ('start_ns', 'end_ns'):
                    edge['md'][field] -= origin
        source['runs'].append(dict(server=server, before=before, after=after,
                                   restore=restore, edges=edges, get=get,
                                   single_tree=True, rows=rows))
    source['release'] = next_event('release')
    source['close'] = next_event('close')
    require(next(records, None) is None)
    return source


def calculate(source):
    require(source['release']['restored'] and len(source['runs']) == len(ORDER)
            and source['guest'] == '6.12.119-arm926-md-lab')
    plan = source['plan']
    require(plan['order'] == [[k*1024, mode == 'check'] for k, mode in ORDER]
            and plan['fit'] is False and plan['client_buffer_B'] == MIB
            and plan['bytes'] == 49*MIB and plan['md_cap_KiB_s'] == 32768)
    windows = []
    for i, (k, mode) in enumerate(ORDER):
        item = source['runs'][i]
        server, get, rows = item['server'], item['get'], item['rows']
        cap = k*MIB
        count = (49+k-1)//k
        require(server['idx'] == i and server['cap'] == k*1024 and
                server['executable'] == ['/usr/sbin/smbd'] and item['single_tree']
                and item['edges']['config'] == plan['inputs'][f'{k*1024}.conf']
                and get['setting'] == rows[0]['result'] == MIB and get['digest'] == ZERO
                and rows[-1]['result'] == 49*MIB and get['count'] == len(rows)
                and rows[0]['start_ns'] == 0 and item['after']['rc'] == 0)
        require([r['event'] for r in rows] ==
                ['begin'] + ['eligible', 'submit', 'recv', 'sink'] * count + ['end'])
        require(all(r['status'] == 0 and r['end_ns'] >= r['start_ns'] for r in rows))
        require(all(a['end_ns'] <= b['start_ns'] for a, b in zip(rows, rows[1:])))
        times = []
        last = 0
        for j in range(count):
            eligible, submit, recv, sink = rows[j*4+1:j*4+5]
            length = min(cap, 49*MIB-j*cap)
            require(all(r['max_read'] == cap and r['cipher_id'] == 1
                        for r in (eligible, submit, recv)))
            require(all(r['offset'] == j*cap and r['length'] == length
                        for r in (submit, recv, sink)))
            require(submit['seq'] == recv['seq'] == j+1 and
                    length == recv['result'] == sink['result'] and
                    sink['file_bytes'] == j*cap+length)
            times.append([submit['end_ns'], recv['end_ns'], sink['end_ns']])
            last = sink['end_ns']
        depth = max(sum(s <= t < r for s, r, _ in times) for t, _, _ in times)
        require(depth == 1)
        gaps = [b-a for a,b in zip([0]+[v[2] for v in times[:-1]], [v[2] for v in times])]
        end = rows[-1]['end_ns']
        before, after = (item[e]['md'] for e in ('before', 'after'))
        require(before['start_ns'] <= before['end_ns'] <= 0 < end <=
                after['start_ns'] <= after['end_ns'])
        progress = None
        if mode == 'check':
            require(item['restore']['md']['status'] == IDLE)
            for x in (before, after):
                require(x['status'][0] == mode and x['status'][2:] == ['0', '0'])
            a, total = map(int, before['status'][1].split('/'))
            b, size = map(int, after['status'][1].split('/'))
            require(total == size and 0 <= a < b < total)
            progress = b-a
        else:
            require(before['status'] == after['status'] == IDLE and item['restore'] is None)
        windows.append(dict(index=i, read_MiB=k, md=mode, md_sector_delta=progress,
                            before=before['status'], after=after['status'],
                            depth=depth, digest=get['digest'], duration_ns=end,
                            reads=count, delivery_gaps_ns=gaps, max_gap_ns=max(gaps),
                            pauses_ge_500ms=sum(n >= 500_000_000 for n in gaps),
                            tail_ns=end-last, rows=times))
    return windows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    path = parser.parse_args().source
    if path.is_dir():
        source = collect(path)
        doc = dict(schema='sim07-arm926-smb-v1', fit=False, source=source,
                   clock='PC CLOCK_MONOTONIC ns relative to GET begin per window',
                   times=['submit_end_ns','recv_end_ns','sink_end_ns'],
                   md='512-byte sector delta between surrounding samples, includes edges',
                   windows=calculate(source))
        print(json.dumps(doc, sort_keys=True, separators=(',', ':')))
    else:
        doc = json.loads(path.read_text())
        require(doc['schema'] == 'sim07-arm926-smb-v1' and doc['fit'] is False
                and doc['windows'] == calculate(doc['source']))
        print(json.dumps(doc['windows'], sort_keys=True, indent=2))
