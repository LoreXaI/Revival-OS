#!/usr/bin/env python3
"""Single ordinary GET. Use observer's monotonic clock to align with TCP."""
import argparse
import collections
import csv
import json
from pathlib import Path


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def rows(path):
    events = []
    with Path(path).open() as f:
        for i, raw in enumerate(csv.DictReader(f), 2):
            row = {k: v if k == 'event' else int(v) for k,v in raw.items()}
            check(row['start_ns'] <= row['end_ns'] <= row['stat_ns'], f'event clock row {i}')
            check(not events or events[-1]['stat_ns'] <= row['start_ns'], f'sequence row {i}')
            check(row['event'] in {'begin','eligible','blocked','submit','recv',
                                  'pending','sink','end','null_req'}, f'unknown event row {i}')
            events.append(row)
    check(events and events[0]['event'] == 'begin' and events[0]['offset']==0, 'need ordinary GET')
    check(sum(r['event']=='begin' for r in events)==1, 'multiple GETs')
    return events


def reduce(path, start_ns=None, deadline_ns=None):
    raw = rows(path)
    begin = raw[0]
    start = begin['start_ns'] if start_ns is None else int(start_ns)
    stop = raw[-1]['stat_ns'] if deadline_ns is None else int(deadline_ns)
    check(start <= begin['start_ns'] <= stop, 'GET outside capture')
    timed = [r for r in raw if r['end_ns']<=stop]
    us = lambda ns: round((ns-start)/1000)
    active, reqs, writes, probes, gaps, errors = {}, [], [], [], [], []
    depth = in_bytes = delivered = peak_bytes = 0
    gap_start, gap_reqs, ended = start, [], False
    submitted, completed, denied = [], [], []
    def gap(end, label):
        gaps.append(dict(start_us=us(gap_start),end_us=us(end),duration_us=round((end-gap_start)/1000),
                         boundary=label,active_at_start=gap_reqs,
                         submitted=submitted[:],completed=completed[:],blocked_us=denied[:],
                         active_at_end=list(active)))
        submitted.clear()
        completed.clear()
        denied.clear()
    for r in timed:
        t, end = r['start_ns'],r['end_ns']
        typ, seq, nr = r['event'],r['seq'],r['length']
        pre, post = r['credit_pre'],r['credit_post']
        off, got, st = r['offset'],r['result'],r['status']
        check(not ended, 'events after end')
        if typ == 'null_req' or (st and typ!='pending'):
            errors.append(dict(event=typ, seq=seq,status=st,at_us=us(end)))
        if typ in ('eligible','blocked'):
            probes.append(dict(at_us=us(end),available=pre,max_dynamic=nr,eligible=typ=='eligible'))
            if typ=='blocked':
                denied.append(us(end))
        elif typ=='submit':
            check(seq>0 and seq not in active and (not reqs or seq>reqs[-1]['seq']), 'sequence')
            item = dict(seq=seq, offset=off, length=nr, pre=pre, post=post,
                        debit=pre-post, full=nr==r['max_read'],
                        submit_us=us(t), submitted_us=us(end), recv_us=None)
            reqs.append(item)
            active[seq] = item
            submitted.append(seq)
            in_bytes += nr
            depth, peak_bytes = max(depth,len(active)), max(peak_bytes,in_bytes)
        elif typ in ('recv','pending'):
            check(seq in active, 'missing submit')
            item = active[seq]
            check(off==item['offset'] and nr==item['length'] and 0<=got<=nr,'READ mismatch')
            if typ=='pending':
                item.setdefault('pending_us',[]).append(us(end))
                continue
            del active[seq]
            lower = [i for i,v in active.items() if v['offset']<off]
            item.update(recv_us=us(end), returned=got, status=st, credit_at_recv=pre,
                        lower_offsets_open=lower)
            completed.append(seq)
            in_bytes-=nr
        elif typ=='sink' and not st:
            check(off==delivered and got==nr and r['file_bytes']==off+got,'file growth mismatch')
            delivered+=got
            gap(end,'sink')
            writes.append(dict(offset=off,length=nr, start_us=us(t),end_us=us(end),
                               stat_us=us(r['stat_ns']), file_bytes=delivered))
            gap_start,gap_reqs=end,list(active)
        elif typ=='end':
            ended=True
            if not st:
                check(not active and got==delivered, 'GET final bytes mismatch')
    if not ended:
        gap(stop,'deadline' if deadline_ns is not None else 'last_observation')
    balances = [b for v in reqs for b in (v['pre'],v['post'])]
    return dict(begin_us=us(begin['start_ns']),last_event_us=us(timed[-1]['end_ns']),
                end_of_observation_us=us(stop),pull_ended=ended,excluded_late=len(raw)-len(timed),
                file_size=begin['length'],window_arg=begin['result'],
                max_read=sorted({r['max_read'] for r in timed if r['max_read']}),
                cipher_ids=sorted({r['cipher_id'] for r in timed if r['cipher_id']}),
                reads=len(reqs),full_read_count=sum(v['full'] for v in reqs),
                completions=len(reqs)-len(active),unresolved=list(active),peak_depth=depth,
                peak_bytes=peak_bytes, delivered=delivered,errors=errors,
                out_of_order=[v['seq'] for v in reqs if v.get('lower_offsets_open')],
                debit_counts=dict(collections.Counter(v['debit'] for v in reqs)),
                min_submit_balance=min(balances,default=None),blocked_checks=sum(not p['eligible'] for p in probes),
                zero_after_submit=sum(v['post']==0 for v in reqs),credit_checks=probes,
                requests=reqs,writes=writes,gaps=gaps)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv')
    p.add_argument('--start-ns',type=int)
    p.add_argument('--deadline-ns',type=int)
    args=p.parse_args()
    print(json.dumps(reduce(args.csv,args.start_ns,args.deadline_ns),indent=2))
