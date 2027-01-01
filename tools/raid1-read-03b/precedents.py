"""READ-03B. Isolate ideas on recorded extents. No counterfactual I/O or time."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1] / 'wiki/docs/testing/evidence/raid1-read-03/v1/bridge3.csv.gz'
SHA = '24eae96240a43e3eaea8d645139833e35f04dfad2b278256fd6e8c5a41765795'
READY = 4160                         # local common comparison, 4 KiB pages
REQUEST = 32
WINDOW = 128


def check(ok, name):
    if not ok:
        raise ValueError(name)


def trace():
    data = BRIDGE.read_bytes()
    check(hashlib.sha256(data).hexdigest() == SHA, 'bridge3 pin')
    raw = gzip.decompress(data)
    validate = runpy.run_path(str(HERE.parent/'raid1-read-03/rca117.py'))['reduce_events']
    obs = validate(raw)['observed']
    events = [tuple(map(int, row.split(b','))) for row in raw.splitlines()[1:]]
    return obs, {kind: [(p, n) for k, w, p, n, *_ in events if k == kind]
                 for kind in (1, 2, 3)}


def front(extents, variant):
    """Emit (contiguous frontier or estimate, credit, decision) in observation order."""
    edge = pending = None
    credit = 0
    for p, n in extents:
        end = p + n
        check(n > 0, 'empty extent')
        if variant == 'future' and edge is not None:
            # One slot. Only fill a real gap when its missing bytes arrive.
            if end <= edge and edge - end <= REQUEST:
                yield edge, credit, 'old'
                continue
            if (pending and edge < p <= pending[1] and end >= pending[0]
                    and end <= edge + 2 * REQUEST):
                pending = min(pending[0], p), max(pending[1], end)
                yield edge, credit, 'hold'
                continue
            if edge < p <= edge + REQUEST and n <= REQUEST and pending is None:
                pending = p, end
                yield edge, credit, 'hold'
                continue
            if p <= edge < end:
                new = end
                if pending and new >= pending[0]:
                    new = max(new, pending[1])
                    pending = None
                credit = min(READY, credit + new - edge)
                edge = new
                yield edge, credit, 'gap' if pending else 'advance'
                continue
        if variant == 'near' and edge is not None and edge - 64 <= p <= edge + REQUEST:
            # Single nearby session. Counting the leap is intentionally challenged.
            if end <= edge:
                yield edge, credit, 'old'
                continue
            credit = min(READY, credit + end - edge)
            edge = end
            yield edge, credit, 'advance'
            continue
        if edge is None or p == edge:
            state = 'advance'
            if variant in ('blocks', 'draw'):
                credit += 4 * ((n + 3) // 4)
            elif variant == 'requests':
                credit += REQUEST
            else:
                credit += n
        else:
            state = 'reset'
            pending = None
            if variant == 'draw':
                credit = 4 if credit > 4 else 0
            elif variant == 'blocks':
                credit = 4 * ((n + 3) // 4)
            else:
                credit = REQUEST if variant == 'requests' else n
        credit = min(READY, credit)
        edge = end
        yield edge, credit, state


def summary(extents, variant):
    states = list(front(extents, variant))
    counts = Counter(state for _, _, state in states)
    ready = [i for i, (_, credit, state) in enumerate(states, 1)
             if credit >= READY and state == 'advance']
    return dict(events=len(states), resets=counts['reset'], held=counts['hold'],
                old=counts['old'], eligible=len(ready), first=ready[0] if ready else None,
                end_credit=states[-1][1], end_page=states[-1][0])


def trigger(reads, remaining):
    """Independent trigger ablation on contiguous input; count planned pages only."""
    issued_to = peak = planned = 0
    for edge, credit, state in front(reads, 'strict'):
        check(state == 'advance', 'contiguous demand required')
        if credit == READY and edge >= issued_to - remaining:
            issued_to = max(edge, issued_to) + WINDOW
            planned += WINDOW
        peak = max(peak, issued_to - edge)
    return dict(planned_pages=planned, peak_ahead=peak, last_ahead=issued_to-edge)


def sessions(reads, slots):
    """Isolate a second exact, independent cursor without forward tolerance."""
    recent = {}
    ready = 0
    for p, n in reads:
        if p not in recent and len(recent) == slots:
            del recent[next(iter(recent))]
        total = min(READY, recent.pop(p, 0) + n)
        recent[p+n] = total
        ready += total == READY
    return ready


def tests(reads, returns, visits):
    # First value is an expected page, not another observed request.
    i = visits.index((292176, 16))
    check(visits[i:i+3] == [(292176, 16), (292144, 16), (292192, 16)], '117 visits')
    witness = [(292112, 32)] + visits[i:i+3]
    edges = [e for e, _, _ in front(witness, 'future')]
    check(edges == [292144, 292144, 292160, 292160], 'unobserved gap')
    # Also challenge the literal four-event interpretation, including a duplicate.
    duplicate = [(p, 16) for p in (292144, 292176, 292144, 292192)]
    check(list(front(duplicate, 'future'))[-1][1] == 16, 'false progress on duplicate')
    inverted = [(292096, 32), (292160, 32), (292128, 32), (292192, 32)]
    check([e for e, _, _ in front(inverted, 'future')] ==
          [292128, 292128, 292192, 292224], 'rejoin on contiguous coverage')
    check(list(front([(0, 32), (16, 32)], 'future'))[-1][1] == 48, 'overlap')
    check(summary([(0, 32)] * 160, 'future')['eligible'] == 0, 'repeat')
    check(list(front([(0, 32), (128, 32)], 'future'))[-1][2] == 'reset', 'far')
    check(sorted(reads) == sorted(returns), 'same demand')
    check(summary(returns, 'future')['held'] == 28 and
          summary(returns, 'future')['resets'] == 0, 'return inversions')
    check(summary(returns, 'future')['end_page'] == reads[-1][0]+reads[-1][1], 'end')
    holes = [(64*i, 32) for i in range(160)]
    small = [(i, 1) for i in range(READY)]
    braided = [(p+i*32, 32) for i in range(160) for p in (0, 100000)]
    check(summary(holes, 'near')['eligible'] and not summary(holes, 'future')['eligible'],
          'forward jumps can falsely train')
    first = {v: summary(small, v)['first'] for v in ('strict', 'blocks', 'requests')}
    check(first == {'strict': 4160, 'blocks': 1040, 'requests': 130}, 'small reads')
    pair = [sessions(braided, n) for n in (1, 2)]
    check(pair == [0, 62], 'separate sessions')
    # Hold the observation stream constant while varying available headroom.
    # Headroom is synthetic, measured in pages, never read from the guest.
    step = REQUEST
    history = []
    for free in (1024, 1024, 256, 63, 31, 0, 256, 1024):
        if free > 4 * step:
            step = min(WINDOW, 2 * step)
        elif 2 * free < step:
            step = max(REQUEST, step // 2)
        history.append(step)
    check(history == [64, 128, 128, 64, 32, 32, 64, 128], 'pressure hysteresis')
    check([trigger(reads, r)['peak_ahead'] for r in (0, 32, 64, 128)] ==
          [128, 160, 192, 256], 'trigger budget')
    check([summary(returns, v)['eligible'] for v in ('strict', 'future', 'near')] ==
          [351, 1960, 1960], 'ablation')
    return dict(visit_frontiers=edges, duplicate_final_credit=16,
                synthetic_pressure_steps=history,
                sparse_false_eligible=summary(holes, 'near')['eligible'],
                one_page_first=first, two_streams_one_then_two_slots=pair)


def main():
    obs, extents = trace()
    reads, returns, visits = (extents[i] for i in (1, 2, 3))
    variants = ('strict', 'future', 'near', 'blocks', 'draw', 'requests')
    report = dict(trace_sha256=SHA, units='pages of 4096 B, event indices from 1',
                  ready=READY, request_pages=sum(n for _, n in reads),
                  recorded_grow512_grants=obs['grants_at_returned_MiB'],
                  counterexamples=tests(reads, returns, visits),
                  triggers={r: trigger(reads, r) for r in (0, 32, 64, 128)})
    for name, stream in [('entry', reads), ('return', returns), ('visits_only', visits)]:
        report[name] = {v: summary(stream, v) for v in variants}
    report['slots'] = {name: [sessions(stream, n) for n in (1, 2)]
                       for name, stream in [('entry', reads), ('return', returns)]}
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
