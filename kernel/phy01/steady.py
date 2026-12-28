#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline S5 reduction for a single already-running RAID1 check, PY01 v1.

The external anchor is sealed by custody, independently of this process.
CLI: steady.py capture.bin anchor.json SHA256_OF_ANCHOR
Both edges are monotonic NAS times bracketing the raw capture. Identity
includes a fingerprint of array UUID, member identities and disk sequences,
the boot fingerprint and the sync thread's start ticks. No custody decisions.
The guest replay derives a separate control from a pinned, *complete* capture.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

import reduce
from reduce import require

GUEST_RAW = 'fab35ab26c3b80d92aeef409f6694fdc720d9df2915816c8c498cf37238fdb80'
GUEST_IMAGE = '1a73dbb3394d96055ca1e672210accfeea64388e66f538c229c3311bb5a38e05'
TARGET = {
    'notes_sha256': '5d949f78a0d7a8af58481028486060442f37d021f69c2f1f4229223ef3711d33',
    'config_sha256': 'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06',
    'md_mod_sha256': '0605f9ac71631c2376597631318813c49dc1b9d322a9289019eb71449f6e45fc',
    'raid1_sha256': '017fd7f2f4536cc85999a25dcfb543bb4effbc64737bba65c945603f5e0de073',
}
U32 = (1 << 32) - 1


def sha(data):
    return hashlib.sha256(data).hexdigest()


def exact(obj, names):
    require(type(obj) is dict and obj.keys() == set(names), 'anchor fields')


def unique(pairs):
    require(len(pairs) == len(dict(pairs)), 'duplicate field')
    return dict(pairs)


def external(raw, anchor, pin):
    """External anchor only. Neither external identity nor HZ is inferred from S5."""
    require(len(anchor) <= 8192 and sha(anchor) == pin, 'external seal')
    a = json.loads(anchor, object_pairs_hook=unique)
    exact(a, ['schema', 'mask', 'generation', 'raw_sha256', 'before', 'after'])
    require(a['schema'] == 'phy01-steady-1' and type(a['mask']) is int
            and a['mask'] in (16, 80) and a['raw_sha256'] == sha(raw), 'scope')
    meta, rows = reduce.decode(raw, a['mask'], 0)
    require(type(a['generation']) is int and a['generation'] == meta['generation'], 'generation')
    stamps = []
    for edge in (a['before'], a['after']):
        exact(edge, [*TARGET, 'ns', 'boot_sha256', 'array_sha256', 'thread', 'thread_start_ticks',
                     'minor', 'max_sectors', 'hz', 'level', 'action', 'healthy'])
        for key in ('boot_sha256', 'array_sha256'):
            require(isinstance(edge[key], str) and re.fullmatch('[a-f0-9]{64}', edge[key])
                    and int(edge[key], 16), 'fingerprint')
        for key in ('ns', 'thread', 'thread_start_ticks', 'minor', 'max_sectors', 'hz', 'level'):
            require(type(edge[key]) is int and 0 <= edge[key] < 2**64, 'unsigned identity')
        require(all(edge[k] == v for k, v in TARGET.items()), 'build')
        require(edge['action'] == 'check' and edge['healthy'] is True and edge['level'] == 1
                and edge['hz'] == 100 and edge['minor'] <= U32 and 0 < edge['thread'] <= U32
                and edge['max_sectors'] > 0 and edge['thread_start_ticks'] > 0, 'identity')
        stamps.append(edge.pop('ns'))
    require(a['before'] == a['after'] and stamps[0] <= meta['start_ns']
            and meta['end_ns'] <= stamps[1], 'edges')
    require(not any(k in ('md_begin', 'md_drain') for _, _, k, _ in rows), 'changed operation')
    return dict(anchor_sha256=pin, raw_sha256=meta['sha256'], source='external',
                start_ns=meta['start_ns'], end_ns=meta['end_ns'], mask=a['mask'],
                result=analyse(rows, a['before'], a['mask']))


def wide(x, field):
    return (x[field + '_hi'] << 32) | x[field + '_lo']


def speed_check(x, hz, maximum):
    """Take unsigned long conversion before halving, including jiffy wrap."""
    done, io, count = [wide(x, k) for k in ('done', 'io', 'mark_cnt')]
    require(count <= done <= io <= maximum, 'check counters')
    denominator = ((x['jiffies'] - x['mark']) & U32) // hz + 1
    speed = ((done - count) & U32) // 2 // denominator + 1
    require(speed == x['currspeed'], 'ARM32 speed')
    require((speed > x['speed_min']) == bool(x['speed_max_checked']), 'limit evaluation')
    return speed > x['speed_min'] and speed > x['speed_max_checked']


def switch_span(rows, tid, start, end):
    """Only between two observations of the producer. No extrapolation at edges."""
    first = current = rows[start][0]
    off = wake = None
    blocked = ready = on = switches = 0
    wakes = []
    for ns, pid, tag, x in rows[start + 1:end]:
        if tag == 'sched_switch' and x['prev'] == tid:
            require(off is None and x['next'] != tid and pid == tid, 'switch out')
            on += ns - current
            off, sleeping = ns, bool(x['state']) and not x['preempt']
        elif tag == 'sched_wake' and x['task'] == tid:
            if off is None:
                require(pid == tid, 'wake outside span')
            else:
                require(sleeping and wake is None, 'duplicate or unexpected wake')
                wake = ns
        elif tag == 'sched_switch' and x['next'] == tid:
            require(pid == x['prev'] and off is not None and sleeping == (wake is not None),
                    'unpaired switch')
            if sleeping:
                wakes.append(dict(out_ns=off, wake_ns=wake, resume_ns=ns))
                blocked += wake - off
                ready += ns - wake
            else:
                ready += ns - off
            switches += 1
            off = wake = None
            current = ns
    require(off is None, 'open switch')
    on += rows[end][0] - current
    require(ready + blocked + on == rows[end][0] - first, 'span')
    return dict(switches=switches, blocked_ns=blocked, ready_ns=ready, on_cpu_span_ns=on,
                wake_cycles=wakes)


def analyse(rows, identity, mask):
    """Validate MD scope and report post-wait work only up to the next wait."""
    tid, maximum = identity['thread'], identity['max_sectors']
    waits, edges, decisions = [], [], []
    enter = follow = pending_speed = None
    request_io = None
    first = True
    over = 0
    last_io = last_done = 0
    for i, (ns, pid, tag, x) in enumerate(rows):
        if not tag.startswith('md_'):
            continue
        require(x['minor'] == identity['minor'], 'minor')
        if tag == 'md_done_sync':
            require(x['ok'] == 1 and x['sectors'] > 0, 'completion')
            if follow is not None:
                if follow['first_done_ns'] is None:
                    follow['first_done_ns'] = ns
                if follow['first_work_ns'] is not None and follow['first_done_after_work_ns'] is None:
                    follow['first_done_after_work_ns'] = ns
            continue
        require(pid == tid, 'sync thread')
        if enter is not None:
            require(tag == 'md_wait_exit', 'producer while waiting')
        if pending_speed is not None:
            require(tag == 'md_wait_enter' and x['reason'] == 1, 'missing limiter')
        if request_io is not None:
            require(tag == 'md_return', 'missing request return')
        if tag == 'md_request':
            request_io = wide(x, 'io')
        elif tag == 'md_return':
            sectors = wide(x, 'sectors')
            require(first or request_io is not None, 'orphan request return')
            require(0 < sectors <= maximum and x['skipped'] in (0, 1), 'request size')
            if request_io is not None:
                require(wide(x, 'io') == request_io + (0 if x['skipped'] else sectors),
                        'request accounting')
            request_io = None
        if 'io_lo' in x:
            io = wide(x, 'io')
            require(last_io <= io <= maximum, 'progress')
            last_io = io
        if tag == 'md_begin':
            require(first and x['hz'] == identity['hz'] and x['level'] == 1 and
                    wide(x, 'max') == maximum and x['window'] == 256 and x['depth'] == 4,
                    'begin')
        elif tag == 'md_drain':
            raise ValueError('check ended')
        elif tag == 'md_speed':
            require(wide(x, 'done') >= last_done, 'completion counter')
            last_done = wide(x, 'done')
            hit = speed_check(x, identity['hz'], maximum)
            if hit:
                pending_speed = i
                over += 1
            decisions.append(dict(ns=ns, speed_KiB_s=x['currspeed'], over=hit,
                                  min_KiB_s=x['speed_min'], max_checked_KiB_s=x['speed_max_checked'],
                                  io_sectors=io, done_sectors=last_done))
        elif tag == 'md_wait_enter':
            why = x['reason']
            require(1 <= why <= 5, 'reason')
            if why == 1:
                require(first or pending_speed is not None, 'unexplained limiter')
            if follow is not None:
                follow['until'] = 'next_wait'
                follow['next_reason'] = why
            follow = pending_speed = None
            enter = (i, why, not first or why != 1)
        elif tag == 'md_wait_exit':
            why = x['reason']
            require(1 <= why <= 5, 'reason')
            if enter is None:
                require(first, 'orphan wait')
                edges.append(dict(side='left', reason=why, ns=ns))
            else:
                left, reason, witnessed = enter
                require(reason == why, 'reason mismatch')
                if why in (1, 3):
                    follow = dict(reason=why, decision_visible=witnessed, enter_ns=rows[left][0],
                                  return_ns=ns, elapsed_ns=ns - rows[left][0],
                                  first_request_ns=None, first_work_ns=None, first_done_ns=None,
                                  first_done_after_work_ns=None, until='right_edge', s7=None)
                    if mask & 64:
                        follow['s7'] = switch_span(rows, tid, left, i)
                    waits.append(follow)
                enter = None
        elif follow is not None:
            if tag == 'md_request' and follow['first_request_ns'] is None:
                follow['first_request_ns'] = ns
            if tag == 'md_return' and not x['skipped'] and follow['first_work_ns'] is None:
                require(follow['first_request_ns'] is not None and wide(x, 'sectors') > 0,
                        'work without request')
                follow['first_work_ns'] = ns
        first = False
    if enter is not None:
        edges.append(dict(side='right', reason=enter[1], ns=rows[enter[0]][0]))
    require(decisions, 'no MD decision')
    return dict(checked=len(decisions), over_limit=over, edges=edges, decisions=decisions,
                waits=waits, open_limiter=pending_speed is not None, open_request=request_io is not None)


def digest_summary(result):
    by_reason = {}
    for why in (1, 3):
        spans = [s for s in result['waits'] if s['reason'] == why]
        by_reason[str(why)] = dict(
            closed=len(spans),
            limiter_edges=sum(not s['decision_visible'] for s in spans),
            s7_pairs=sum(s['s7']['switches'] for s in spans if s['s7']),
            first_work=sum(s['first_work_ns'] is not None for s in spans),
            first_completion=sum(s['first_done_ns'] is not None for s in spans),
            repeated_limit_before_work=sum(s.get('next_reason') == 1 and s['first_work_ns'] is None
                                           for s in spans),
            completion_after_work=sum(s['first_done_after_work_ns'] is not None for s in spans))
    return dict(checked=result['checked'], over_limit=result['over_limit'],
                censored=[(e['side'], e['reason']) for e in result['edges']],
                open_limiter=result['open_limiter'], open_request=result['open_request'], waits=by_reason,
                result_sha256=sha(json.dumps(result, sort_keys=True).encode()))


def replay(raw):
    """Decode first, slice in memory by event ordinal. Never forge a new header."""
    require(sha(raw) == GUEST_RAW, 'guest pin')
    meta, rows = reduce.decode(raw, 80, 0)
    native = reduce.md(rows)
    begin, = [(pid, x) for _, pid, tag, x in rows if tag == 'md_begin']
    identity = dict(thread=begin[0], minor=begin[1]['minor'], hz=begin[1]['hz'],
                    max_sectors=wide(begin[1], 'max'))
    require(identity == dict(thread=167, minor=0, hz=100, max_sectors=128896), 'guest identity')
    views = {}
    for name, start, stop in [('complete', 0, len(rows)), ('without_begin', 58, len(rows)),
                              ('between_waits', 960, 4800), ('checkpoint_edges', 340, 738)]:
        view = rows[start:stop]
        reduced = analyse(view, identity, 80)
        views[name] = dict(start=start, stop_exclusive=stop,
                           legacy_unanchored=reduce.md(view)['unanchored'],
                           **digest_summary(reduced))
    require(views['complete']['checked'] == native['checked'] and
            views['complete']['result_sha256'] == views['without_begin']['result_sha256'],
            'replay changed')
    return dict(schema='phy01-steady-replay-1', raw_sha256=meta['sha256'],
                guest_image_sha256=GUEST_IMAGE, views=views,
                limits=['One guest capture. Subseries reuse its verified md_begin and are not independent.',
                        'External edge identity exercised on synthetic fixtures only. No physical validation.',
                        'First work means positive non-skipped return. Completion may refer to earlier work.',
                        'A next wait closes the search. Edge-censored waits give no elapsed or S7 cost.',
                        'S7 spans include IRQ time. No inference of barrier cost or runnable queue length.'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('anchor', type=Path, nargs='?')
    cli.add_argument('pin', nargs='?')
    cli.add_argument('--replay', action='store_true')
    args = cli.parse_args()
    require(args.capture.is_file() and args.capture.stat().st_size <= 4194304, 'capture bound')
    data = args.capture.read_bytes()
    if args.replay:
        require(not args.anchor and not args.pin, 'unexpected anchor')
        result = replay(data)
    else:
        require(args.anchor and args.anchor.is_file() and args.anchor.stat().st_size <= 8192, 'anchor')
        result = external(data, args.anchor.read_bytes(), args.pin)
    print(json.dumps(result, indent=2, sort_keys=True))
