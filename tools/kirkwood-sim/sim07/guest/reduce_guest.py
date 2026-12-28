"""Validate the complete single-boot console before reducing any interval."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def diff(begin, end):
    return {k: end[k] - v for k, v in begin.items()}


def windows(text, plan):
    lines = iter([x.split()[1:] for x in text.splitlines() if x.startswith('SIM07 ')])

    def take(name):
        row = next(lines, [])
        require(row and row[0] == name, f'expected {name}')
        return row[1:]

    release, cpu = take('BOOT')
    require(release == '6.12.119-arm926-md-lab' and cpu.startswith('armv5'), 'guest')
    labels = take('EVENT')
    require(labels == 'index monotonic_ns cpu_ns user_us system_us nvcsw nivcsw'.split(),
            'event schema')

    def read(name, i):
        row = list(map(int, take(name)))
        require(len(row) == len(labels) and row[0] == i and min(row) >= 0, 'event')
        return dict(zip(labels[1:], row[1:]))

    result = []
    previous_end = 0
    for index, arm in enumerate('ABBA'):
        number, role, count, retransmits = take('WINDOW')
        count = int(count)
        require(int(number) == index and role == arm and int(retransmits) >= 0, 'order')
        require(0 <= count <= 512 and (arm == plan['concurrent'] or not count), 'worker')
        gaps, cpu_ns, waits, requests = [], [], [], []
        for i in range(16):
            req = read('request', i)
            begin = read('begin', i)
            produced = read('produced', i)
            if plan.get('wait_ns'):
                wake = read('wake', i)
                elapsed = wake['monotonic_ns'] - produced['monotonic_ns']
                require(elapsed >= plan['wait_ns'][arm][i], 'premature wake')
                waits.append(elapsed)
            else:
                wake = produced
            sent = read('sent', i)
            sink = read('sink', i)
            if not i:
                start, server_start = req, begin
                last_sent = prev = req['monotonic_ns']
                require(prev >= previous_end, 'window overlap')
            require(prev <= req['monotonic_ns'] <= begin['monotonic_ns']
                    and last_sent <= begin['monotonic_ns'] <= produced['monotonic_ns']
                    and wake['monotonic_ns'] <= min(sent['monotonic_ns'], sink['monotonic_ns']),
                    'causal order')
            # The consumer can finish reading before the sender resumes from write.
            gap = sink['monotonic_ns'] - prev
            require(gap > 0, 'zero interval')
            gaps.append(gap)
            prev, last_sent = sink['monotonic_ns'], sent['monotonic_ns']
            cost = produced['cpu_ns'] - begin['cpu_ns']
            require(cost >= plan['service_cpu_ns'], 'CPU work incomplete')
            cpu_ns.append(cost)
            requests.append(dict(request=i+1, gap_ns=gap, cpu_ns=cost,
                                 cpu_wall_ns=produced['monotonic_ns']-begin['monotonic_ns'],
                                 pause=gap >= plan['pause_ns'],
                                 wait_ns=wake['monotonic_ns']-produced['monotonic_ns'],
                                 sink_ns=prev, requested_ns=req['monotonic_ns'],
                                 server_user_us=produced['user_us']-begin['user_us'],
                                 server_system_us=produced['system_us']-begin['system_us']))
        previous_end = max(prev, last_sent)
        work = []
        if arm == plan['concurrent']:
            baseline = read('work', 0)
            require(baseline['monotonic_ns'] >= start['monotonic_ns'], 'worker start')
            for i in range(1, count+1):
                now = read('work', i)
                require(now['monotonic_ns'] > baseline['monotonic_ns'] and
                        now['cpu_ns'] - baseline['cpu_ns'] >= plan['work_cpu_ns'], 'progress')
                baseline = now
                work.append(now['monotonic_ns'])
            previous_end = max(previous_end, baseline['monotonic_ns'])
        inside = sum(x <= prev for x in work)
        for request in requests:
            request['cumulative_work'] = sum(x <= request['sink_ns'] for x in work)
        pauses = [x for x in gaps if x >= plan['pause_ns']]
        result.append(dict(index=index, arm=arm, elapsed_ns=sum(gaps), gaps_ns=gaps,
                           max_gap_ns=max(gaps), pauses=len(pauses), pause_sum_ns=sum(pauses),
                           wait_intervals_ns=waits, work_completed=inside,
                           work_drain=len(work)-inside, retrans_before_close=int(retransmits),
                           bytes=plan['requests']*plan['response_bytes'],
                           server=diff(server_start, sent), client=diff(start, sink),
                           service_cpu_ns=sum(cpu_ns), requests=requests))
    require(not take('CLOSED') and next(lines, None) is None, 'incomplete closure')
    return result


def reduce_guest(folder):
    def load(name):
        return json.loads((folder / f'{name}.json').read_text())
    plan, start, end = map(load, ('plan', 'start', 'end'))
    console, = [f for f in (folder / 'console.log', folder / 'console.txt') if f.is_file()]
    require(start['plan_sha256'] == sha(folder / 'plan.json') and
            re.fullmatch('[a-f0-9]{64}', start['freeze_sha256']), 'plan or freeze')
    require(end['sha256'] == plan['sha256'] and end['console_sha256'] == sha(console)
            and end['rc'] == 0, 'inputs or capture changed')
    p = plan['plan']
    require(p['order'] == 'ABBA' and p['requests'] == 16 and p['depth'] == 1
            and p['response_bytes'] == 65536 and p['service_cpu_ns'] == 80_000_000
            and p['fit'] is False and p['split'] == 'validation', 'geometry')
    if p['schema'] == 'sim07-arm926-v1':
        require(p['concurrent'] == 'B' and p['work_cpu_ns'] == 20_000_000
                and p['pause_ns'] == 130_000_000 and 'wait_ns' not in p, 'CPU profile')
    else:
        require(p['schema'] == 'sim07-arm926-wait-v1' and p['concurrent'] is None
                and p['pause_ns'] == 300_000_000 and p['wait_ns'] ==
                {'A': [80_000_000]*16, 'B': [0, 0, 0, 320_000_000]*4}, 'wait profile')
    return dict(session=plan['session'], plan_sha256=start['plan_sha256'],
                freeze_sha256=start['freeze_sha256'], console_sha256=sha(console),
                windows=windows(console.read_text(), p))


def pack(folder):
    """Preserve CRLF from the serial console and reproduce each JSON byte."""
    files = ('console.log', 'start.json', 'end.json', 'plan.json')
    raw = {name: (folder/name).read_bytes().decode('ascii') for name in files}
    return dict(schema='sim07-arm926-replay-v1', raw=raw, observed=reduce_guest(folder),
                sha256={name: sha(folder/name) for name in files})


def replay(bundle):
    # Fixed file names only. No shell, guest, credentials or other lab inputs.
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ('console.log', 'start.json', 'end.json', 'plan.json'):
            (folder/name).write_bytes(bundle['raw'][name].encode('ascii'))
        require(pack(folder) == bundle, 'mismatch in raw data, digest or derived metrics')
    return bundle['observed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='session directory or public replay JSON')
    parser.add_argument('--pack', action='store_true', help='include the four original files')
    args = parser.parse_args()
    if args.pack:
        result = pack(args.source)
    elif args.source.is_file():
        result = replay(json.loads(args.source.read_text()))
    else:
        result = reduce_guest(args.source)
    print(json.dumps(result, indent=2, sort_keys=True))
