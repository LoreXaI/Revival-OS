# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent cf20505 and e08 QK-01 classification. No production cost inference."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import re
import struct
import sys

NS = 10**9
TICK = NS // 100
PROTECT = 'storage-protection'
HEALTH = 'revival-storage-health'
EVENTS = 'revival-storage-events'
WORKER = '5b7d540f1150d188c8350bf3bf3cd95da9e37b44ccfb0aebb7fba25280f41cb5'


def need(condition, why):
    if not condition:
        raise ValueError(why)


def classify(stock, stages, rc, children, replacement, receipt):
    # children are return codes of direct protection children in exec order.
    labels = [stage for stage, args in stages]
    if rc is None:
        return 'censored'
    need(len(stages) >= 2 and stages[0] == ('begin', []), 'missing QKS')
    last, args = stages[-1]
    if last in ('lock8', 'lock9', 'stopping'):
        need(len(stages) == 2 and not replacement and receipt is None, 'skip path')
        if stock:
            need(rc == 0 and not children, 'stock skip not silent')
            if last == 'stopping':
                need(not args, 'stop')
                return 'silent_stopping'
            need(len(args) == 1 and 0 < int(args[0]) <= 255, 'lock status')
            return 'silent_' + last + '_rc' + args[0]
        need(args == ['75'] and rc == 75 and
             children == {'lock8': [75], 'lock9': [0, 75]}.get(last), 'busy evidence')
        return 'busy_' + last
    need(labels[:2] == ['begin', 'admitted'] and labels.count('admitted') == 1, 'admission')
    need([v[0] for k, v in stages if k == 'disk'] == ['0', '1'], 'disk coverage')
    need(all(k in ('power', 'disk', 'smart') for k in labels[2:-2 if stock else -1]), 'sampling phases')
    if stock:
        need(rc == 0 and not replacement and receipt is None and labels[-2] == 'published', 'stock publication')
        if last == 'no_call':
            need(not children and not args, 'unexpected evaluator')
            return 'published_no_call'
        need(last == 'eval_return' and len(args) == 1 and children == [int(args[0])], 'evaluator rc')
        return 'published_call_rc' + args[0]
    need(last == 'submit' and replacement and children == [0, 0] and rc in (0, 75), 'submission')
    need(receipt is not None and args == [str(receipt['input_uptime'])], 'receipt mismatch')
    return 'submit_receipt_rc' + str(rc)


def stock_skip(locks, calls):
    need(1 <= len(locks) <= 2 and all(x is not None for x in locks), 'stock lock coverage')
    if locks[-1]:
        need(not any(locks[:-1]) and not calls, 'call after lock failure')
        return 'silent_lock' + str(7 + len(locks)) + '_rc' + str(locks[-1])
    need(not any(locks), 'lock order')
    return None


def analyze(folder, stock, loaded):
    raw = (folder/'events').read_bytes()
    console = (folder/'console').read_bytes()
    text = console.decode().replace('\r', '')
    need(text.count('QK_IDLE_DONE') == 1 and 'Kernel panic' not in text, 'guest completion')
    bounds = re.findall(r'^MARK (open|close) (\d+) \d+$', text, re.M)
    need([k for k, v in bounds] == ['open', 'close'], 'marks')
    lo, hi = [int(v) for k, v in bounds]
    need(abs(hi-lo-300*NS) < NS // 10, 'duration')
    traces = defaultdict(list)
    for line in text.splitlines():
        if line.startswith('QKS '):
            _, t, pid, role, stage, *args = line.split()
            need(re.fullmatch(r'\d+\.\d\d', t) and role in ('sample', 'thermal'), 'QKS format')
            traces[int(pid)].append((int(t.replace('.', ''))*TICK, role, stage, args))
    births, images, exits = {}, defaultdict(list), {}
    last = -1
    for t, val, pid, kind, name in struct.iter_unpack('<QQII24s', raw):
        tag = chr(kind)
        need(last <= t and tag in 'FTEXSW', 'order')
        last = t
        if tag in 'FT':
            need(pid not in births, 'pid reuse')
            births[pid] = (t, val)
        if tag == 'E':
            need(val == pid and pid not in exits, 'exec identity')
            images[pid].append((t, name.split(b'\0')[0].decode('ascii')))
        if tag == 'X':
            need(pid not in exits, 'duplicate exit')
            exits[pid] = (t, val)
    need(last >= hi, 'trace truncated')
    def child_rc(pid):
        if pid not in exits:
            return None
        raw = exits[pid][1]
        need(raw % 256 == 0, 'signal exit')
        return raw // 256
    children, flocks = defaultdict(list), defaultdict(list)
    for pid, (t, parent) in births.items():
        if any(n == PROTECT for _, n in images.get(pid, ())):
            children[parent].append(pid)
        if any(n == 'flock' for _, n in images.get(pid, ())):
            flocks[parent].append(pid)
    roots = re.findall(r'^ROOT (\w+) (\d+)$', text, re.M)
    need([label for label, p in roots] == 'thermal lcd supervise cron web samba torrent nfs log ssh'.split(),
         'root coverage')
    need(len(set(roots)) == len({pid for _, pid in roots}) and
         all(births[int(p)][0] <= lo and exits.get(int(p), (hi+1, 0))[0] > hi for _, p in roots),
         'service ended')
    loads = re.findall(r'^QK_LOAD (\d+) (\d+) (\d+) (\d+) (\d+)$', text, re.M)
    need(len(loads) == int(loaded), 'load marker')
    load = None
    if loaded:
        pid, checksum, late, peak, end = map(int, loads[0])
        t, parent = births[pid]
        need(parent == 1 and lo <= t < end <= exits[pid][0] <= hi and child_rc(pid) == 0, 'worker')
        need(0 <= late <= 2900 and (late > 0) == (peak >= NS//10), 'worker timing')
        load = dict(sum=checksum, late=late, peak_ns=peak, closed_ns=end-lo)
    histories = re.findall(r'^QKH (.*)$', text, re.M)
    need(len(histories) == 1, 'history')
    history = json.loads(histories[0])
    rows = history.get('receipts', [])
    ids = [r['id'] for r in rows]
    if stock:
        need(not rows, 'unexpected history format')
    else:
        need(0 < len(ids) < 32 and ids == sorted(set(ids)) and ids[-1] == history['evaluated_id'], 'receipt coverage')
    assigned, result = set(), []
    for pid, cmds in images.items():
        src = [(t, n) for t, n in cmds if n in (HEALTH, EVENTS)]
        if not src:
            continue
        (start, name), = src
        end, _ = exits.get(pid, (None, None))
        rc = child_rc(pid)
        repl = [t for t, n in cmds if n == PROTECT and t > start]
        calls = [c for c in children[pid] if images[c][0][0] >= start]
        need(len(repl) <= 1 and all(len(images[c]) == 1 for c in calls), 'child identity')
        codes = [child_rc(c) for c in calls]
        locks = [c for c in flocks[pid] if images[c][0][0] >= start] if stock else []
        lock_rc = [child_rc(c) for c in locks]
        if end and stock:
            prior = start
            for c in locks + calls:
                need(len(images[c]) == 1 and prior <= images[c][0][0] <= exits[c][0] <= end, 'lock timing')
                prior = exits[c][0]
            failed = stock_skip(lock_rc, codes)
        if end:
            need(all(start <= images[c][0][0] <= exits[c][0] <= (repl or [end])[0] for c in calls), 'child order')
        receipt = None
        if repl and end:
            receipt, = [r for r in rows if repl[0] <= r['id'] <= end]
            need(receipt['id'] not in assigned, 'ambiguous receipt')
            assigned.add(receipt['id'])
        trace = traces.pop(pid, [])
        for i, (ts, role, stage, args) in enumerate(trace):
            need(ts + TICK > start and ts <= (end or last) and role == trace[0][1]
                 and (not i or ts >= trace[i-1][0]), 'trace clock or role')
        if name == EVENTS:
            need(not trace, 'event markers')
            role = 'events'
            if not end:
                status = 'censored'
            elif stock:
                need(not repl and rc == 0 and len(codes) <= 1, 'stock event')
                status = 'call_rc' + str(codes[0]) if codes else failed or 'no_observed_call'
                if codes:
                    need(lock_rc == [0, 0], 'admission missing')
            elif repl:
                need(receipt and codes == [0, 0] and rc in (0, 75), 'event submission')
                status = 'submit_receipt_rc' + str(rc)
            else:
                need(rc == 75 and codes in ([75], [0, 75]), 'event skip')
                status = 'busy_lock' + str(7 + len(codes))
        else:
            role = trace[0][1] if trace else 'unknown'
            status = classify(stock, [(x[2], x[3]) for x in trace], rc, codes, bool(repl), receipt)
            if stock and end:
                expected = failed or ('silent_stopping' if lock_rc == [0] else None)
                need(status == expected if expected else status.startswith('published'), 'flock vs QKS')
        result.append(dict(role=role, flock_rc=lock_rc, exec_ns=start-lo, exit_ns=end-lo if end else None, status=status,
            censored_at_close=bool(start <= hi and (not end or end > hi)), rc=rc,
            child_rc=codes, markers=[[t-lo, stage, *args] for t, _, stage, args in trace],
            receipt_ns=receipt['id']-lo if receipt else None))
    need(not traces and sorted(assigned) == ids, 'coverage')
    def tally(items):
        return dict(Counter(x['role'] + '.' + x['status'] for x in items))
    evidence = None
    if not stock:
        evidence = dict(count=len(rows), stale=sum(not r['current'] for r in rows),
                        expired=sum(r['expired'] for r in rows), policy_mismatch=sum(not r['policy_match'] for r in rows),
                        markers=re.findall(r'^QKE (pending|overflow|last-skip)$', text, re.M))
    return dict(receipt_snapshot=evidence, pins=[sha256(blob).hexdigest() for blob in (console, raw)], duration_ns=hi-lo,
                all_exec=tally(result), in_window=tally(x for x in result if 0 < x['exec_ns'] <= hi-lo
                                                      and not x['censored_at_close']),
                cut_at_close=sum(x['censored_at_close'] for x in result), load=load, tasks=result)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    out = {}
    for loaded in (False, True):
        for stock in (True, False):
            name = ('work-stock' if stock else 'work-ref') if loaded else ('stock' if stock else 'reference')
            pins = json.loads((root/('input-'+name)/'pins.json').read_text())
            if loaded:
                need(pins['/qk-run'] == WORKER, 'unexpected worker')
            out[name] = analyze(root/name, stock, loaded)
            out[name]['inputs'] = pins
    for name in ('stock', 'reference'):
        loaded = out['work-ref' if name == 'reference' else 'work-stock']['inputs']
        need(out[name]['inputs'] == {k:v for k,v in loaded.items() if k != '/qk-run'}, 'profile drift')
    different = {k for k, v in out['stock']['inputs'].items() if out['reference']['inputs'][k] != v}
    need(len(different) == 9 and all(k.startswith('/usr/') and '/thermal/' not in k for k in different),
         'baseline vs functional intervention')
    print(json.dumps(out, indent=2, sort_keys=True))
