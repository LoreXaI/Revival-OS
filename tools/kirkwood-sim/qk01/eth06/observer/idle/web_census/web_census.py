# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only census of complete SYS-01 web cycles. Output has no host paths or PIDs.

The trace shows births, parent IDs, exec basenames and exits. Source lines and
shell operations are a reconstruction for the pinned, healthy synthetic LAN,
not decoded argv. No inference of physical load from guest scheduler time.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import struct

MANIFEST = 'ccc40aa8a182cc2712708efd68a479333b178b5bfce26ffbc712348078cabf87'
B9 = 'ab2001cca92182ee5bfafc0fa1681532178173c1'
SYS = 'f4f1d65c42e7f3d81e6fda787e8acd41bd773411'
BASE = 'buildroot/package/revival-lan-observer/'
SOURCES = {
    'A': (BASE+'revival-observer-auto', '66e86d6eeb3a2b51e29802ddfa97280e7bcfc0d4e66eaeaa3e2ee10d6f7f2ec3'),
    'N': ('buildroot/full-system/network-native', '18094269d153b7d4f25712a8db2e3353e0cc3efb5b65e813e4727b3425c84506'),
    'T': (BASE+'revival-web-tls', '388fbccfbdf9c4bc5da4846cdb726dd1398cf890abe8aa32346dfc601c42c95c'),
    'P': (BASE+'web-access-policy.sh', '1ecde8e9dfbdc6c0ce0f4e23953be857b441bcf644212c17fca77bc38b8c7d1c'),
    'V': (BASE+'web-access-policy.sh', '9534d974cbd26ee150e39cc3550df76e296779013f6fc106dedc36982edd745f'),
}
EVENT = struct.Struct('<QQII24s')


def require(ok, label):
    if not ok:
        raise ValueError(label)


def pinned(file, expected):
    data = file.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, 'source digest mismatch')
    return data


def mapping(variant):
    """Build the expected parent and exec path independently of the records."""
    ops = []
    section = 'lan'

    def add(parent, op, name, source):
        index = len(ops) + 1
        ops.append(dict(slot=index, parent=parent, phase=section, shell=op,
                        execs=[name] if name else [], at=source))
        return index

    def policy(line, alt):
        return 'V:'+str(alt) if variant else 'P:'+str(line)

    def private(parent, caller):
        point = caller + ' ' + policy(30, 54)
        add(parent, 'pipe-left', 'ls', point)
        add(parent, 'pipe-right', 'awk', point)

    def validate(parent, source):
        add(parent, 'pipe-left:printf', '', source + ' P:3')
        add(parent, 'pipe-right', 'awk', source + ' P:3')

    lan = add(0, 'substitution:web_current_lan', '', 'A:133 ' + policy(43, 67))
    private(lan, policy(44, 68))
    native = add(lan, 'substitution:current', 'network-native', policy(45, 69) + ' N:21-29')
    add(native, 'substitution:uid', 'id', 'N:13')
    prefix = add(native, 'substitution:address_prefix', '', 'N:26')
    add(prefix, 'pipe-left:ip', 'busybox', 'N:16')
    add(prefix, 'pipe-right', 'awk', 'N:16')
    add(lan, 'substitution:carrier', 'cat', policy(50, 74))
    if variant:
        sub = add(lan, 'substitution:web_check_network', '', 'V:84')
        add(sub, 'here-document', 'awk', 'V:5-38')
    else:
        validate(lan, 'P:60')
        sub = add(lan, 'substitution:network', '', 'P:61')
        add(sub, 'pipe-left:printf', '', 'P:61')
        add(sub, 'pipe-right', 'awk', 'P:61-72')
        validate(lan, 'P:73')

    section = 'tls_policy'
    tls = add(0, 'substitution:observer-cycle', 'revival-web-tls', 'A:136 T:137-178')
    add(tls, 'substitution:uid', 'id', 'T:131')
    before = add(tls, 'substitution:observer_stamp', '', 'T:143')
    add(before, 'stat:before', 'stat', 'T:120-128')
    private(tls, 'T:149 ' + policy(136, 147))
    saved = add(tls, 'substitution:web_saved_listener', '', policy(142, 153))
    private(saved, policy(124, 135))
    add(saved, 'pipe-left:printf', '', policy(127, 138))
    add(saved, 'pipe-right', 'cmp', policy(127, 138))
    add(tls, 'substitution:web_effective_listener', '', 'T:156 ' + policy(107, 118))
    if variant:
        add(tls, 'here-document', 'awk', 'T:162 V:61 V:42 V:5-38')
    else:
        validate(tls, 'T:162 P:37')
    fingerprint = add(tls, 'substitution:fingerprint', '', 'T:166')
    add(fingerprint, 'pipe-left', 'sha256sum', 'T:29')
    add(fingerprint, 'pipe-right', 'cut', 'T:29')
    after = add(tls, 'substitution:observer_stamp', '', 'T:169')
    add(after, 'stat:after', 'stat', 'T:120-128')
    section = 'sleep'
    add(0, 'delay', 'sleep', 'A:159')
    return ops


def read_trace(raw, root):
    """Parse only descendants, retaining every E record for a given birth."""
    members = {root}
    rows = {}
    seen = set()
    last = 0
    for t, val, pid, code, name in EVENT.iter_unpack(raw):
        tag = chr(code)
        require(t >= last and tag in 'FTWESX', 'event order or type')
        last = t
        if tag in 'FT':
            require(pid not in seen, 'reused task')
            seen.add(pid)
            if val in members:
                members.add(pid)
                rows[pid] = dict(t=t, tag=tag, parent=val, execs=[], runtime=0,
                                 comm=name.partition(b'\0')[0].decode('ascii'))
        if pid not in rows:
            continue
        row = rows[pid]
        if tag == 'E':
            require(pid == val and 'exit' not in row, 'exec identity')
            row['execs'].append(name.partition(b'\0')[0].decode('ascii'))
        if tag == 'X':
            require('exit' not in row, 'multiple exits')
            row.update(exit=t, status=val)
        if tag == 'S':
            require(val >= row['runtime'], 'runtime order')
            row.update(runtime=val, runtime_at=t)
    require(root in seen, 'root missing')
    return rows, last


def cycle(rows, ops, lo, hi):
    tasks = [p for p, r in rows.items() if lo < r['t'] <= hi]
    require(len(tasks) == len(ops), 'birth count')
    positions = {p: i for i, p in enumerate(tasks, 1)}
    for pid, op in zip(tasks, ops):
        row = rows[pid]
        require(row['tag'] == 'F', 'unexpected thread')
        require(positions.get(row['parent'], 0) == op['parent'], 'parent mismatch')
        if not op['parent']:
            require(row['parent'] not in rows, 'outside parent')
        require(row['execs'] == op['execs'], 'exec sequence mismatch')
        ancestor = op['parent']
        while ancestor and not ops[ancestor - 1]['execs']:
            ancestor = ops[ancestor - 1]['parent']
        comm = ops[ancestor - 1]['execs'][-1] if ancestor else 'qk-web'
        require(row['comm'] == comm, 'forking image')
        require(row.get('status') == 0 and row['exit'] <= hi, 'exit status or boundary')
        # Last scheduler switch after exit includes terminal sleep cleanup.
        require(row.get('runtime_at', -1) >= row['exit'], 'missing final runtime')
    return [rows[pid]['runtime'] for pid in tasks]


def census(folder, expected, ops):
    hashes = expected['console_trace_sha256']
    console = pinned(folder/'console', hashes[0]).decode(errors='replace').replace('\r', '')
    raw = pinned(folder/'events', hashes[1])
    require(console.count('QK_IDLE_DONE') == 1 and 'Kernel panic' not in console, 'shutdown')
    root, = re.findall(r'^ROOT web (\d+)$', console, re.M)
    marks = re.findall(r'^MARK (open|close) (\d+) \d+$', console, re.M)
    require([key for key, _ in marks] == ['open', 'close'], 'markers')
    start, stop = [int(t) for _, t in marks]
    rows, last = read_trace(raw, int(root))
    require(last >= stop and abs(stop - start - 300_000_000_000) < 100_000_000, 'span')
    ends = sorted(r['exit'] for r in rows.values()
                  if 'sleep' in r['execs'] and start < r.get('exit', 0) <= stop)
    spans = list(zip(ends, ends[1:]))
    profiles = [cycle(rows, ops, lo, hi) for lo, hi in spans]
    n = len(spans)
    period = median(hi - lo for lo, hi in spans)
    counts = Counter(k for op in ops for k in op['execs'])
    pattern = [len(ops), counts['awk'], counts['sha256sum'], counts['stat'], n]
    require(expected['web'] == dict(cycles=n, period_ns=period, patterns=[pattern]),
            'historical web summary mismatch')
    by_slot = [sum(col) for col in zip(*profiles)]
    by_phase = Counter()
    for op, total in zip(ops, by_slot):
        by_phase[op['phase']] += total
    cuts = sum(start < r['t'] <= stop and not (ends[0] < r['t'] <= ends[-1])
               for r in rows.values())
    return dict(console_trace_sha256=hashes, cycles=n, births_checked=n*len(ops),
                edge_births_excluded=cuts, period_median_ns=int(period),
                guest_runtime_ns_sum_by_slot=by_slot, guest_runtime_ns_sum_by_phase=by_phase)


def extract(archive, integrated, b9=None, sys01=None):
    original = json.loads(pinned(integrated, MANIFEST))
    sources = {}
    for alias, (file, digest) in SOURCES.items():
        path = sys01 if alias == 'V' else b9
        if path is not None:
            pinned(path/file, digest)
        sources[alias] = dict(path=file, sha256=digest, commit=SYS if alias == 'V' else B9)
    variants, cases = {}, {}
    for variant, name in [(False, 'baseline'), (True, 'web_patch')]:
        ops = mapping(variant)
        images = [op['execs'] for op in ops]
        variants[name] = dict(slots=ops, tasks=len(ops),
                              phases=Counter(op['phase'] for op in ops),
                              no_exec=images.count([]), multi_exec=sum(len(v)>1 for v in images),
                              exec_histogram=Counter(im for seq in images for im in seq))
        for arm in (('web', 'both') if variant else ('ref', 'fan')):
            pins = original['arm_pins'][arm]
            require(pins['web'] == SOURCES['V' if variant else 'P'][1], 'web library')
            for phase in ('near', 'offset', 'standby'):
                case = phase+'-'+arm
                cases[case] = dict(mapping=name, **census(archive/case, original['cases'][case], ops))
    require(set(cases) == set(original['cases']), 'unmatched archived cell')
    return dict(schema='sys01-web-task-census-v1', integrated_sha256=MANIFEST,
                sources=sources, variants=variants, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('integrated', type=Path)
    parser.add_argument('--b9', type=Path, help='optional b9 source checkout')
    parser.add_argument('--sys01', type=Path, help='optional SYS-01 checkout')
    args = parser.parse_args()
    print(json.dumps(extract(args.archive, args.integrated, args.b9, args.sys01),
                     indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
