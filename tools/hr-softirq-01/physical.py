# SPDX-License-Identifier: GPL-2.0
"""HR-SOFTIRQ-01, offline GE0 replay. No endpoint or executable code in input.

The archive adapter exports receiver clocks verbatim. It renumbers tasks in
first-appearance order within each capture, retaining idle as 0. No wall
clock, machine identity, boot identifier or process command is exported.
"""
import argparse
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path
import zlib

import continuity
import dispatch
import periodic
import trace

check = trace.require
TCP = ('total_retrans', 'total_rto', 'dsack_dups', 'bytes_retrans',
       'reord_seen', 'rcv_ooopack', 'data_segs_out', 'segs_in', 'segs_out')
RADII = (290, 300, 310, 320, 330, 490, 500, 510, 520, 530)
ORIGINAL = ('ge0-01', 'ge0-hr-01', 'ge0-cadence-02')


def digest(data):
    return sha256(data).hexdigest()


def sanitize(blob, roles):
    h, rows = trace.unpack(blob)
    known = {0: 0}

    def remap(pid):
        return known.setdefault(pid, len(known))

    clean = bytearray(blob[:trace.HEADER.size])
    for ns, owner, group, event, args in rows:
        owner = remap(owner)
        if group == 7:
            if event == 1:
                args[:2] = list(map(remap, args[:2]))
            if event in (2, 3, 11):
                args[0] = remap(args[0])
        clean += trace.RECORD.pack(ns, owner, group, event, *args)
    check(trace.unpack(clean)[0] == h, 'modified header')
    return dict(sha256=digest(clean), original_sha256=digest(blob),
                tasks={tag: known[k] for tag, k in roles.items() if k in known},
                abi2_zlib_b64=b64encode(zlib.compress(clean, 9)).decode('ascii'))


def restore(record):
    c = zlib.decompressobj()
    raw = c.decompress(b64decode(record['abi2_zlib_b64'], validate=True), 4194305)
    check(c.eof and not c.unused_data and len(raw) <= 4194304 and
          digest(raw) == record['sha256'], 'packed trace')
    return raw


def counters(lines):
    out = {}
    for i, line in enumerate(lines):
        k, *t = line.split()
        if k == 'cpu':
            v = list(map(int, t))
            out.update(busy=sum(v[:3]+v[5:8]), idle=v[3], io=v[4], softirq_ticks=v[6], irq_ticks=v[5])
        if k == 'softirq':
            out[t[0][:-1]] = int(t[1])
        if k == 'softnet':
            out.update(zip(('processed', 'dropped', 'squeeze'), [int(x, 16) for x in t[:3]], strict=True))
        if k == 'ge0':
            out['ge0_'+t[0]] = int(t[1])
        if k == 'irq' and 'eth0' in t:
            out['GE0_irq'] = int(t[1])
        if k in ('Tcp:', 'TcpExt:') and t[0].isalpha():
            names = lines[i+1].split()
            check(names[0] == k, 'counter header')
            for name, value in zip(t, names[1:], strict=True):
                if name in ('TCPBacklogDrop', 'TCPBacklogCoalesce', 'TCPRcvQDrop',
                            'TCPLossProbes', 'TCPTimeouts', 'RetransSegs', 'TCPZeroWindowDrop'):
                    out[k+name] = int(value)
    return out


def delta(before, after):
    check(before.keys() == after.keys(), 'different counter fields')
    result = {k: after[k]-v for k, v in before.items()}
    check(all(v >= 0 for v in result.values()), 'regressing counter')
    return result


def mib(raw):
    title, *lines = raw.decode('ascii').splitlines()
    result = {}
    for s in lines:
        k, v = s.strip().split(': ')
        check(k.replace('_', '').isalnum() and k not in result, 'counter name')
        result[k] = int(v)
    check(title == 'NIC statistics:' and len(result) == 40, 'incomplete MIB')
    return result


def export(path, roles):
    files = {}

    def fetch(leaf):
        b = (path/leaf).read_bytes()
        files[leaf] = digest(b)
        return b

    result = json.loads(fetch('result.json'))
    fetch('independent-post.json')
    check(result['independently_restored'] and result['shell_end'] and
          result['ssh_rc'] == 0, 'return')
    series = []
    for i, step in enumerate(result['steps']):
        prefix = f'{i:02}.'
        read = lambda name: json.loads(fetch(prefix+name+'.json'))
        check(step['index'] == i and step['quiet_edges_match'] and step['capture_bound']
              and step['post_confirmed'] and step['receiver_complete']
              and step['receiver_returncode'] == 0, 'incomplete arm')
        rx, tx, nas, cpu = map(read, ('rx', 'tx', 'nas-tcp', 'counters'))
        check(tx['status'] == 'ok' and tx['bytes_enqueued'] == rx['mib']*1048576, 'sender')
        check(rx['mode'] == step['mode'] and rx['verified'] == step['rx_verified'] and
              step['asset'] in ('rx84-16', 'rx84-13'), 'receiver')
        fields = {k: rx[k] for k in ('mode', 'mib', 'verified', 'cpu_ns', 'first_ns',
                                     'elapsed_ns', 'start_mono_ns', 'gaps_ns')}
        item = dict(profile=step['profile'], control=int(step['asset'][-2:]), rx=fields,
                    cpu=[counters(cpu[k]) for k in ('before', 'after')], mac=[])
        for side in ('pre', 'post'):
            blob = fetch(prefix+'mib-'+side+'.txt')
            check(digest(blob) == step['mib_'+side]['sha256'], 'MIB hash')
            item['mac'].append(mib(blob))
        for key, sources in [('sender', [tx['tcp_info_before'], tx['tcp_info_after_receiver']]),
                             ('nas', [nas[k]['decoded'] for k in ('before', 'after')])]:
            item[key] = [{k: d['fields'][k] for k in TCP if k in d['fields']} for d in sources]
        if step['trace_header']:
            blob = fetch(f'trace.{i}.bin')
            check(digest(blob) == result['archived'][f'{i}.bin'] and
                  trace.unpack(blob)[0] == step['trace_header'], 'collector')
            item['trace'] = sanitize(blob, roles)
        series.append(item)
    return dict(complete=result['complete'], stderr=result['stderr_present'],
                inputs=files, doses=series)


def inspect(item):
    rx = item['rx']
    mac, cpu, sender, nas = (delta(*item[k]) for k in ('mac', 'cpu', 'sender', 'nas'))
    check(len(mac) == 40 and rx['mode'] in ('copy', 'full') and
          rx['verified'] is (rx['mode'] == 'full'), 'mode or MIB')
    stats = continuity.rx84(rx, control=item['control'], busy_ticks=cpu['busy'])
    times = periodic.edges(rx)
    slow = [t for t, g in zip(times[:-1], rx['gaps_ns']) if g > 2000000]
    phase = lambda stamps: sum(7000000 <= t % 10000000 < 9000000 for t in stamps)
    report = dict(profile=item['profile'], mode=rx['mode'], stats=stats,
                  pairs={p: len(periodic.pairs(rx, p)) for p in RADII},
                  phase_7_9=[phase(slow), phase(times[:-1])],
                  mac=mac, counts=cpu, sender=sender, nas=nas)
    if item['profile'] == 'ref':
        check('trace' not in item, 'unexpected owner')
        return report
    blob = restore(item['trace'])
    h, rows = trace.unpack(blob)
    check(h['start'] <= rx['start_mono_ns'] < times[-1] <= h['end'], 'clock bounds')
    if item['profile'] == 'hr':
        check(h['mode'] == 2 and not h['mask'], 'HR with probe')
        return report
    check(item['profile'] == 'obs' and h['mode'] == 1 and h['mask'] in (963, 704), 'OBS')
    observed = trace.report(blob, rx)
    points = [p for p in trace.decisions(h, rows) if times[0] <= p['at_ns'] < times[-1]]
    report.update(trace=observed, dispatch=dispatch.report(h, rows, rx),
                  steady=dict(checks=len(points), changes=sum(p['changed'] for p in points),
                              first_max_ns=max(p['elapsed_ns'] for p in points if p['index'] == 1),
                              eligible=sum(bool(p['pending'] and not p['flags'] & 12) for p in points)),
                  tasks={k: periodic.report(h, rows, rx, tid, separate=item['trace']['tasks'].get('lcd'))
                         for k, tid in item['trace']['tasks'].items()})
    return report


def replay(data):
    check(data['schema'] == 'hr01-ge0-1' and set(data['turns']) == set(ORIGINAL), 'turns')
    results = {}
    for name in ORIGINAL:
        turn = data['turns'][name]
        diag = name == 'ge0-01'
        check(turn['complete'] is (not diag) and turn['stderr'] is diag, 'status')
        series = turn['doses']
        expected = (['ref', 'obs', 'ref', 'ref'] if diag else
                    ['ref', 'hr', 'hr', 'ref', 'hr'] if name == 'ge0-hr-01' else
                    ['ref', 'obs', 'ref'] * 2)
        check([d['profile'] for d in series] == expected, 'order')
        for i, d in enumerate(series):
            full = name != 'ge0-cadence-02' and i == len(series)-1
            check(d['rx']['mib'] == (16 if diag else 256) and
                  d['rx']['mode'] == ('full' if full else 'copy') and
                  d['control'] == (13 if i >= 3 and name == 'ge0-cadence-02' else 16), 'protocol')
        records = [inspect(item) for item in series]
        stats = [r['stats'] for r in records]
        result = dict(diagnostic_only=diag, doses=records)
        if name == 'ge0-hr-01':
            result['contrast'] = continuity.contrast(*stats[:4])
        else:
            result['probe'] = [continuity.probe_cost(*stats[i:i+3]) for i in range(0, len(stats)-2, 3)]
        results[name] = result
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--private', type=Path, help='archived directory with the three B exports')
    parser.add_argument('--roles', type=Path, help='reviewed numeric task IDs per turn, private only')
    parser.add_argument('--details', action='store_true')
    args = parser.parse_args()
    if args.private:
        roles = json.loads(args.roles.read_text()) if args.roles else {}
        data = dict(schema='hr01-ge0-1', turns={
            name: export(args.private/('hr-softirq-01-'+name), roles.get(name, {})) for name in ORIGINAL})
    else:
        data = json.loads(args.capture.read_bytes())
    summary = replay(data)
    if args.private:
        with args.capture.open('x') as out:
            json.dump(data, out, sort_keys=True, separators=(',', ':'), allow_nan=False)
            out.write('\n')
    if args.details:
        print(json.dumps(summary, indent=2, allow_nan=False))
    else:
        for name, turn in summary.items():
            for i, item in enumerate(turn['doses']):
                stats = item['stats']
                print(name, i, item['profile'], item['mode'], round(stats['delivered_MiB_s'], 3),
                      stats['all']['p99_ns'], stats['all']['tails'][2]['excess_ns'],
                      item['sender'].get('total_retrans'), item['sender'].get('dsack_dups'))


if __name__ == '__main__':
    main()
