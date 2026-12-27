# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate a completed local ARM ABI run, independent of NAS and clocks."""
import csv
import json
from pathlib import Path
import sys

if __package__:
    from .stage import digest, inspect, relocate, require
else:
    from stage import digest, inspect, relocate, require

MIB = 1 << 20
CASES = (131072, 131073, 131088, 131200, 135104, 135105,
         MIB+79, MIB+80, MIB+81, 8*MIB+80)
# first CBC, first ECB, subsequent bytes
LOTS = {'direct120': (122880,)*3, 'iov120': (122880,)*3,
        'iov132': (135168,)*3, 'first128': (131216, 131168, 131072)}


def split(n, first, rest):
    k = min(n, first)
    parts = [k]
    n -= k
    full, tail = divmod(n, rest)
    return parts + full*[rest] + ([tail] if tail else [])


def read(path):
    with path.open(newline='') as stream:
        return [(tag, *map(int, nums)) for tag, *nums in csv.reader(stream)]


def lot(name, n):
    first, ecb, rest = LOTS[name]
    padding = (-n) % 16
    mac = split(n+padding+64, first, rest)
    stream = split(n+padding+16, ecb, rest)
    scatter = name != 'direct120' and (not padding or len(mac) > 1)
    gathered = 0 if scatter else min(n, first-64)
    if len(mac) > 1 and padding:
        gathered += mac[-1]-padding
    # The unmodified bridge emits "marvell" for a completed TX. The test
    # twin binds host AES-NI instead. Never infer a provider from that label.
    row = ('marvell', n, 0, len(mac), len(stream), sum(mac), sum(stream),
           max(mac), gathered, n, first+32)
    calls = [('child', 1, 180224, 180224)]
    calls.extend(('op', 1, 4 if not i and scatter else 1, k) for i,k in enumerate(mac))
    calls.append(('child', 0, 180224, 180224))
    calls.extend(('op', 0, 1, k) for k in stream)
    return row, calls


def check(root, name):
    def trace(case):
        return [read(root/'trace'/(name+'-'+case+ext)) for ext in ('.csv', '.events')]
    binary = inspect(root/'target'/(name+'.so'))
    isolated = inspect(root/'isolated'/(name+'.so'))
    require(isolated == relocate(binary, b'/run/revival-smb/s1.csv\0',
                                 b'/run/sys01-proof/s1.csv\0'), 'D relocation')
    first, ecb, _ = LOTS[name]
    rows, calls = trace('boundaries')
    expected = [lot(name,n) for n in CASES[1:]]
    small = ('small', CASES[0], *(0,)*9)
    require(rows == [small] + [r for r,_ in expected], 'boundary counters')
    require(calls == [k for _,events in expected for k in events], 'actual child and vectors')
    routes, events = trace('shapes')
    require([r[0] for r in routes] == ['small']*5 + ['marvell']*4 +
            ['layout', 'shape', 'shape', 'control', 'cipher', 'cipher', 'layout'] +
            ['small']*3 + ['marvell'], 'routes')
    require([r[2] for r in routes] == [0]*16 + [-25]*3 + [0], 'GnuTLS allocation faults')
    applicable = [lot(name, n) for n in (131073, 163839, 163840, 163841, 8*MIB+80)]
    require([r for r in routes if r[0]=='marvell'] == [r for r,_ in applicable]
            and events == [k for _,ops in applicable for k in ops], 'eligible routes')
    declines = 0
    for test in ('fallback', 'decline'):
        records, events = trace(test)
        require(not events and records == [small] + [
            ('decline', n, 0, 0, 0, 0, 0, 0,
             0 if test=='fallback' or name!='direct120' and (not n%16 or n>first-64)
             else min(first-64,n), 0, first+32) for n in CASES[1:]], test)
        declines += sum(row[0] == 'decline' for row in records)
    base, ops = lot(name,MIB+80)
    withdrawn = 0
    for fault in ('accept_ecb','send_eintr','recv_eintr','sndbuf'):
        records, events = trace(fault)
        mac = fault in ('accept_ecb','recv_eintr')
        changed = fault == 'recv_eintr'
        expected = ('discard', MIB+80, -40, base[3] if mac else 0, int(changed),
                    base[5] if mac else 0, ecb if changed else 0, first if mac else 0,
                    base[8], ecb-16 if changed else 0, first+32)
        require(records == [expected], fault)
        if fault == 'sndbuf':
            require(events[-1] == ('short',8192), 'short write')
            events = events[:-1]
        end = 2 if not mac else base[3]+1+(3 if changed else 0)
        require(events == ops[:end], 'unexpected operation or retry')
        withdrawn += 1
    return dict(name=name, target_sha256=digest(binary), isolated_sha256=digest(isolated),
                size_B=len(isolated), workspace_B=first+32, fallback_before_send=declines,
                discarded_no_retry=withdrawn,
                roundtrips_twin=sum(r[2] == 0 for r in routes + rows),
                accelerated_twin=sum(r[0] == 'marvell' for r in routes + rows),
                allocator_errors=sum(r[2] == -25 for r in routes),
                aligned=[dict(read_B=row[1]-80, cbc=row[3], ecb=row[4], gathered_B=row[8])
                         for row in rows if row[1]-80 in (MIB,8*MIB)])


def main(root):
    print(json.dumps(dict(origin='qemu-arm ARM926, Samba 4.22.11 private API P4',
                          twin_provider='host AES-NI', child_snd_rcv_B=180224,
                          nas=False, timing=False, profiles=[check(root,k) for k in LOTS]),
                     sort_keys=True, indent=2))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
