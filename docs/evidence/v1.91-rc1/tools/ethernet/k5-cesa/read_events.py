"""Client monotonic GET observation. Callback, sink and verified file bytes are distinct."""
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import k5_export as k

FIELDS = ('first_event_ns', 'last_event_ns', 'submit', 'recv_ok', 'callback_bytes',
          'minimum_recv_offset', 'pending', 'sink', 'sink_bytes', 'first_recv_ns')


def extract(path, w):
    start = w['start_ns']
    stop = start + w['useful_ns']
    active = {}
    failures = []
    seen = set()
    first = minimum = first_recv = None
    last = start
    recv = callback = sinks = delivered = 0
    with path.open() as handle:
        for record in csv.DictReader(handle):
            end = int(record['end_ns'])
            if end > stop:
                break
            begin = int(record['start_ns'])
            k.check(last <= begin <= end, 'READ event chronology')
            last = end
            event = record['event']
            if first is None:
                k.check(event == 'begin', 'GET start')
                first = begin
            seq, offset, length, result, status = (int(record[key])
                                                   for key in ('seq', 'offset', 'length', 'result', 'status'))
            if status and event != 'pending':
                k.check(event in ('recv', 'end'), 'unknown READ failure')
                failures.append(dict(event=event, request=seq, offset=offset, status=status,
                                     start_ns=begin, end_ns=end))
            if event == 'submit':
                k.check(seq > 0 and seq not in seen and 0 < length <= w['read_max_bytes']
                        and int(record['max_read']) == w['read_max_bytes']
                        and int(record['cipher_id']) == 1, 'READ submission')
                seen.add(seq)
                active[seq] = (offset, length)
            elif event == 'recv':
                k.check(active.pop(seq) == (offset, length) and 0 <= result <= length, 'READ callback')
                if status:
                    k.check(result == 0, 'unexpected error payload')
                    continue
                recv += 1
                callback += result
                minimum = min(minimum, offset) if minimum is not None else offset
                first_recv = first_recv or end
            elif event == 'sink':
                k.check(offset == delivered and result == length and int(record['file_bytes']) == offset+result,
                        'sink position')
                sinks += 1
                delivered += result
            else:
                k.check(event in ('eligible', 'blocked', 'pending', 'begin', 'end'), 'unknown GET event')
    return observation(dict(failures=failures, first_event_ns=first, last_event_ns=last, submit=len(seen), recv_ok=recv,
                            callback_bytes=callback, minimum_recv_offset=minimum, pending=len(active),
                            sink=sinks, sink_bytes=delivered, first_recv_ns=first_recv), w)


def observation(raw, w):
    values = {key: raw[key] for key in FIELDS}
    for key, value in values.items():
        if key not in ('minimum_recv_offset', 'first_recv_ns') or value is not None:
            k.count(value)
    k.check(w['start_ns'] <= values['first_event_ns'] <= values['last_event_ns']
            <= w['start_ns'] + w['useful_ns'], 'outside application observation')
    failures = []
    for failure in raw.get('failures', []):
        event = failure['event']
        x = {name: k.count(failure[name]) for name in ('request', 'offset', 'status', 'start_ns', 'end_ns')}
        k.check(event in ('recv', 'end') and 0 < x['status'] <= 2**32-1
                and (event == 'recv') == (0 < x['request'] <= values['submit'])
                and values['first_event_ns'] <= x['start_ns'] <= x['end_ns'] <= values['last_event_ns'],
                'invalid READ failure')
        failures.append(dict(x, event=event))
    if failures:
        k.check(w['status'] != 'success', 'unreported protocol failure')
        values['failures'] = failures
    if w['smb_status'] == 'protocol_timeout':
        k.check(any(f['event'] == 'recv' and f['status'] == 0xc00000b5 for f in failures),
                'timeout without failed READ')
    failed = sum(f['event'] == 'recv' for f in failures)
    k.check(values['pending'] + values['recv_ok'] + failed == values['submit']
            and values['sink_bytes'] <= values['callback_bytes'] <= values['recv_ok']*w['read_max_bytes']
            and (values['sink'] == 0) == (values['sink_bytes'] == 0)
            and w['pending_requests'] in (None, values['pending']), 'READ and sink counts')
    if values['recv_ok']:
        k.check(values['first_event_ns'] <= values['first_recv_ns'] <= values['last_event_ns']
                and values['minimum_recv_offset'] is not None, 'callback position')
    else:
        k.check(values['first_recv_ns'] is None and values['minimum_recv_offset'] is None, 'no callback')
    return k.reasons(dict(values, clock='client-monotonic', cutoff_ns=w['start_ns']+w['useful_ns']),
                     'no_callback')
