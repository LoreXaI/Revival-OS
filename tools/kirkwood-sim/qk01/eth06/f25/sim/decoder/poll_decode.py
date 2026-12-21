"""Decode one frozen ETH-T0 v4 page zero and its chronological ARM32 poll stream."""
import argparse
import sys
import hashlib
import json
from pathlib import Path
from struct import Struct

# v4 t0_sample on little-endian ARM, reason enum instead of a pointer.
RECORD = Struct('<8Q8I2Q4I2Q4I4IQ')
REASONS = ('', 'zero', 'both', 'tx', 'refill', 'budget', 'write')
TAGS = (('t0-h3-v4', 9), ('tx', 14), ('poll', 12), ('dma', 12),
        ('fill', 8), ('drain', 8), ('ie', 8), ('irq', 17), ('napi', 17))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def header(text):
    check(text.isascii() and text.endswith('\n') and len(text) < 4096, 'incomplete page')
    rows = text.splitlines()
    check(len(rows) >= 9, 'missing totals')
    result = {}
    for row, (tag, count) in zip(rows, TAGS):
        vals = row.split(' ')
        check(len(vals) == count+1 and vals[0] == tag, 'header ' + tag)
        check(all(s.isdecimal() and len(s) <= 20 and int(s) < 2**64 and str(int(s)) == s
                  for s in vals[1:]), 'unsigned ' + tag)
        result[tag] = list(map(int, vals[1:]))
    return result, rows[9:]


def decode_one(buf, pos, ordinal, previous, known):
    fields = RECORD.unpack_from(buf, pos*RECORD.size)
    i, start, req, done, write, tail, pair, n = fields[:8]
    budget, tx, rx, ok, failed, links, accepted, code = fields[8:16]
    irq0, irq1, locks, work, returned = fields[-5:]
    check(0 < code < len(REASONS), 'reason code')
    why = REASONS[code]
    check(i == ordinal and previous <= start <= tail <= returned, 'id or poll clock')
    check(tx <= 64 and ok+failed <= 64 and failed <= 1 and accepted <= 1 and rx+links <= budget,
          'credits')
    check((why == 'zero') == (budget == 0) and (budget or not (tx or ok or failed or n))
          and (why == 'budget') == (budget > 0 and rx+links == budget)
          and (why not in ('tx', 'both') or tx == 64)
          and (why not in ('refill', 'both') or ok == 64), 'poll reason')
    issued = why == 'write'
    check((start <= req <= done <= write <= tail and n) if issued else
          not (req or done or write or accepted), 'invalid completion')
    physical = [fields[16:22], fields[22:28]]
    for j, slot in enumerate(physical):
        check(not slot[5] and (j < n or not any(slot)), 'padding or unused cause')
    line = [i, budget, tx, rx, ok, failed, links, why, accepted, start, req, done, write, tail, pair, n]
    reads, last = [], start
    for j in range(min(n, 2)):
        main_at, ext_at, raw, main, ext, _ = physical[((n if n > 1 else 0)+j) & 1]
        check(last <= main_at and not main & ~raw and not main & ~0x07f803fe, 'main read')
        check((main_at <= ext_at) if main & 2 else not (ext_at or ext), 'ext read')
        last = ext_at if main & 2 else main_at
        check((main == 0) == (issued and j+1 == min(n, 2)), 'terminal cause')
        idx = ((1 if main & 0x07f80000 else 0) | (2 if ext & 255 else 0) |
               (4 if main & 0x3fc else 0) | (8 if ext & 0x00110000 else 0))
        known[idx or (16 if main else 0)] += 1
        line.extend((main_at, raw, main, ext_at, ext))
        reads.append(dict(main_ns=main_at, main_raw=raw, main_masked=main,
                          ext_ns=ext_at if main & 2 else None, ext_raw=ext if main & 2 else None))
    check(last <= (req if issued else tail), 'late cause')
    line.extend((irq0, irq1, locks, work, returned))
    return dict(poll_id=i, budget=budget, tx_desc=tx, rx_desc=rx, refill=ok, failed=failed,
                links=links, reason=why, complete_done=bool(accepted) if issued else None,
                entry_ns=start, request_ns=req if issued else None, result_ns=done if issued else None,
                rearm_ns=write if issued else None, tail_ns=tail, body_return_ns=returned,
                clock_pair_delta_ns=pair, reads=reads, omitted_reads=n-len(reads),
                irq_entries=[irq0, irq1], queue_lock_calls=locks, residual=work), ' '.join(map(str, line))


def validate_totals(h, seen, irq, records, known, all_polls):
    p, d, t, e = (h[k] for k in ('poll', 'dma', 'tx', 'ie'))
    check(sum(h['irq']) == irq and h['napi'][0] == p[3] and sum(h['napi']) < 2**32,
          'cause counters')
    check(all(a <= b for a, b in zip(known, h['napi'])), 'cause frequency')
    check(seen == p[0] == sum(p[1:4]) and p[4] <= p[3], 'poll totals')
    check(t[12] <= d[9] and sum(h['drain']) == d[10], 'lock totals')
    check(d[3] == p[7] and p[6] == d[6] and p[8] == sum(p[9:11]), 'RX DMA')
    check(d[4]+d[5]+d[7] == p[5]+d[11], 'TX release')
    accepted = t[0]-t[1]-t[2]
    check(t[3] == d[8]+t[1] and t[3] <= t[0] and
          sum(h['fill']) == accepted == t[4]+d[1]+t[9], 'TX outcomes')
    check(e[2] == t[4] and sum(e[:3]) == accepted and e[1] <= d[2]+t[10] and
          t[4] <= t[5] and t[11] <= accepted, 'TX submit')
    check(e[3] <= p[5] and e[4] <= d[11] and e[5] <= e[3]+e[4] and
          max(e[6:]) <= d[10], 'reclaim')
    if not t[8]:
        check(t[7] == t[5]+d[0]+t[6]+d[1]+t[9]+d[2]+t[10], 'TX descriptors')
    sample = [len(records), sum(r['budget'] == 0 for r in records),
              sum(r['reason'] not in ('zero', 'write') for r in records),
              sum(r['reason'] == 'write' for r in records),
              sum(r['complete_done'] is False for r in records)]
    sample.extend(sum(r[key] for r in records) for key in ('tx_desc', 'rx_desc', 'refill', 'failed'))
    sample.append(sum(known)+sum(r['omitted_reads'] for r in records))
    totals = p[:9]+[sum(h['napi'])]
    check(all(a <= b for a, b in zip(sample, totals)) and (not all_polls or sample == totals),
          'sample totals')
    if all_polls and not d[11] and not any(r['links'] for r in records):
        check(sum(r['queue_lock_calls'] for r in records) == p[11]+d[9]+d[10], 'queue locks')


def capture(meta, payload, capacity, circular):
    check(type(capacity) is int and capacity in (256, 4096, 16384, 32768, 65536) and
          type(circular) is bool and not (capacity == 256 and circular),
          'geometry')
    h, text = header(meta)
    port, idx, stride, seen, saved, lost, pending, offset, irq = h['t0-h3-v4']
    check(port < 2 and 0 < idx < 2**31 and 0 < stride < 2**32 and irq < 2**32 and
          not pending and not offset, 'unfrozen or wrong page')
    chosen = (seen+stride-1)//stride
    check(saved == min(chosen, capacity) and lost == chosen-saved, 'coverage')
    check(len(payload) == saved*RECORD.size and len(text) == min(saved, 2), 'stream length')
    first = lost if circular else 0
    known, previous, polls = [0]*17, 0, []
    for pos in range(saved):
        item, line = decode_one(payload, pos, 1+(pos+first)*stride, previous, known)
        check(pos >= 2 or text[pos] == line, 'page cross-check')
        previous = item['body_return_ns']
        polls.append(item)
    validate_totals(h, seen, irq, polls, known, seen == saved)
    return dict(schema='eth-t0-poll-bin-v1', fit_allowed=False, source='unattested',
                page_sha256=hashlib.sha256(meta.encode('ascii')).hexdigest(),
                stream_sha256=hashlib.sha256(payload).hexdigest(),
                bank=port, ifindex=idx, capacity=capacity, circular=circular,
                stride=stride, seen=seen, saved=saved, lost=lost, skipped=seen-chosen,
                overwritten=lost if circular else 0, discarded=0 if circular else lost,
                retained='all_selected' if not lost else ('tail' if circular else 'head'),
                metadata=h, polls=polls)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('page', type=Path)
    p.add_argument('binary', type=Path)
    p.add_argument('--capacity', type=int, required=True)
    p.add_argument('--circular', action='store_true')
    a = p.parse_args()
    result = capture(a.page.read_bytes().decode('ascii'), a.binary.read_bytes(), a.capacity, a.circular)
    json.dump(result, sys.stdout, separators=(',', ':'))
    print()
