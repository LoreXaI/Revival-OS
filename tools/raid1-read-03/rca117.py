"""RAID1-READ-03. Reconcile DIAG-V3 bridge3 visits, not wall time or physical I/O."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import runpy

RAW = '8cf195311d1049060823ec4a902a4add9c483032d267c99b64cb3e515e311211'
REDUCER = 'fa28c154d4af85ceadaf9cd04e631b0cf511c16ad2318c0421cff5090bcce8c9'
HEADER = 'event,worker,page,count_pages,next_page,begin_page,expected,grant_count'
PAGE = 4096
MIB = 1024**2
START = 1024 * MIB // PAGE
STEP = 128
TAIL = 32


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def export(directory, timeline):
    """Reuse the original guest, mountstats and cache validator before export."""
    raw = (directory / 'run/console').read_bytes()
    require(sha(raw) == RAW and sha(timeline.read_bytes()) == REDUCER, 'original pins')
    metadata = runpy.run_path(str(timeline))['parse'](directory)
    require(metadata['reads'] == 2117 and metadata['cache_hits'] == 2116
            and not metadata['read_backsteps'] and not metadata['resets_without_break'],
            'historical reduction')
    workers = {}
    out = [HEADER]
    for line in raw.splitlines():
        if line.startswith(b'EV '):
            k, w, p, n, *rest = map(int, line.split()[1:])
            if k in (1, 2):
                require(p % PAGE == 0 and n % PAGE == 0, 'unaligned RPC')
                p, n = p // PAGE, n // PAGE
            out.append(','.join(map(str, [k, workers.setdefault(w, len(workers)), p, n, *rest])))
    return ('\n'.join(out)+'\n').encode('ascii')


def reconstruct(last):
    # A sufficient Linux 6.12.119 path, not observed f_ra or cache contents.
    # If the subsequent worker reaches the first missing page with prev_pos
    # advanced by its 16-page splice, init size is 32 and async_size is 16.
    marker = last + STEP
    miss = marker + TAIL
    sync_size, sync_async = 32, 16
    expected = miss + sync_size - sync_async
    # The delayed marker looks for a hole in the next 32 pages. The sync
    # window has supplied the last page, so the search bound is exceeded.
    next_miss = marker + 1 + TAIL
    require(next_miss - marker > TAIL and next_miss <= miss + sync_size, 'native scan')
    # The marker at expected sees async_size=16. After the ordinary kernel
    # growth to size=async_size=32 the following native marker is eligible.
    return [[miss, 0, 4], [marker, 0, 4], [expected, 1, 4], [miss+sync_size, 1, 5]]


def reduce_events(raw):
    header, *lines = raw.decode('ascii').splitlines()
    require(header == HEADER and len(lines) == 7608, 'trace dimensions')
    rows = [list(map(int, line.split(','))) for line in lines]
    active, visits, opened, closed, grants, cuts = {}, [], [], [], [], {}
    progress = target = begin = breaks = peak = 0
    boundaries = (16, 96, 112, 116, 117, 118, 128, 192, 264)
    for k, w, page, count, nxt, start, good, total in rows:
        require(w in (0, 1) and count > 0, 'worker and count')
        if k == 1:
            require(w not in active and page == (opened[-1][1] if opened else START),
                    'noncontiguous request')
            active[w] = (page, page + count)
            opened.append(active[w])
            peak = max(peak, len(active))
        elif k == 2:
            require(active.pop(w, None) == (page, page + count), 'unmatched READ')
            closed.append(page)
            progress += count * PAGE
            for cut in boundaries:
                if progress >= cut * MIB:
                    cuts.setdefault(str(cut), len(grants))
        elif k == 3:
            require(w in active and active[w][0] <= page < page+count <= active[w][1],
                    'unattributed visit')
            require(nxt == target and start == begin and total == len(grants), 'state before visit')
            visits.append(dict(worker=w, read=active[w], page=page, count=count,
                               expected=good, next_page=nxt, grants=total))
        elif k in (4, 5):
            v = visits[-1]
            require('decision' not in v and (w, page, count, good) ==
                    (v['worker'], v['page'], v['count'], v['expected'])
                    and nxt == target and total == len(grants), 'visit decision')
            v['decision'] = k
            if k == 4:
                target = 0
                breaks += 1
            else:
                require(good and count <= TAIL, 'unexpected admission')
                if not target:
                    begin = page
                else:
                    require(page == target, 'silent restart')
                target = page + TAIL
            require(start == begin, 'run origin')
        elif k == 6:
            require(visits[-1]['decision'] == 5 and target == page + TAIL and
                    start == begin and page - begin >= 4096 and total == len(grants)+1
                    and nxt == page + STEP, 'grant')
            target = nxt
            grants.append((page, progress, len(visits)))
        else:
            raise ValueError('unknown event')
    require(not active and len(opened) == 2117 and len(visits) == 1586 and
            len(grants) == 202 and breaks == 133, 'totals')
    last, returned, cursor = grants[-1]
    tail = visits[cursor:]
    spans, fail = [], Counter()
    for v in tail:
        if v['decision'] == 4:
            fail[v['expected']] += 1
        elif not v['next_page']:
            spans.append([v['page'], 0])
        else:
            spans[-1][1] = v['page'] - spans[-1][0]
    observed = [[v['page'], v['expected'], v['decision']] for v in tail[:4]]
    require(observed == reconstruct(last), 'incompatible local reconstruction')
    require(tail[0]['read'][0] == tail[1]['read'][1] and tail[0]['worker'] != tail[1]['worker'],
            'adjacent workers')
    thresholds = (256, 512, 1024, 2048, 4096)
    return dict(raw_console_sha256=RAW, events_sha256=sha(raw), page_bytes=PAGE,
                scope='ARM926 bridge3 only. NFSD return order, no timestamps or media throughput.',
                observed=dict(reads=len(opened), max_inflight=peak,
                              contiguous_in_order=True, read_return_backsteps=sum(a>b for a,b in zip(closed,closed[1:])),
                              grants_at_returned_MiB=cuts, last_grant_page=last,
                              returned_before_last_grant_B=returned,
                              nominal_last_interval_pages=[last+TAIL,last+TAIL+STEP],
                              first_visits_after_last=tail[:4], tail_visits=len(tail),
                              tail_break_expected_false=fail[0], tail_break_other=fail[1],
                              tail_runs=len(spans), max_run_start_and_delta_pages=max(spans,key=lambda x:x[1]),
                              runs_reaching_delta_pages={str(t):sum(delta>=t for _,delta in spans) for t in thresholds}),
                limits='Counts on a frozen trace. A new grant changes future visits. Sync vs async, prev_pos, memory pressure and physical overlap unobserved.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('events', type=Path, help='anonymous CSV.gz')
    parser.add_argument('--export', nargs=2, type=Path, metavar=('BRIDGE3','TIMELINE_PY'))
    args = parser.parse_args()
    if args.export:
        data = export(*args.export)
        reduce_events(data)
        with args.events.open('xb') as f:
            f.write(gzip.compress(data, mtime=0))
    print(json.dumps(reduce_events(gzip.decompress(args.events.read_bytes())), indent=2))


if __name__ == '__main__':
    main()
