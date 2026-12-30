"""Replay on the NAS monotonic clock. All intervals are half-open, in ns."""
from bisect import bisect_right
from collections import defaultdict


def check(ok, label):
    if not ok:
        raise ValueError(label)


def dist(samples):
    x = sorted(samples)
    if not x:
        return None
    return dict(n=len(x), sum_ns=sum(x), max_ns=x[-1],
                **{'p%d_ns' % q: x[(q*len(x)-1)//100] for q in (50, 95, 99)})


class NetRx:
    """Single-core unavailable intervals for a hypothetical ready task.

    No interpolation of unseen work. An arrival waits only for the end of
    the current interval. Uniform arrivals are a sensitivity, not a workload.
    """
    def __init__(self, intervals):
        self.starts, self.ends, self.area = [], [], [0]
        for lo, hi in intervals:
            check(0 <= lo < hi and (not self.ends or self.ends[-1] <= lo), 'NET_RX order')
            if self.ends and lo == self.ends[-1]:
                self.ends[-1] = hi
                self.area[-1] += hi-lo
            else:
                self.starts.append(lo)
                self.ends.append(hi)
                self.area.append(self.area[-1]+hi-lo)

    def wait(self, at):
        i = bisect_right(self.starts, at)-1
        return max(0, self.ends[i]-at) if i >= 0 else 0

    def before(self, at):
        return self.area[bisect_right(self.starts, at)]-self.wait(at)

    def coverage(self, edges):
        check(len(edges) >= 2 and edges[0] >= 0, 'clock')
        total, slow, slow_net, slow_n = 0, 0, 0, 0
        for a, b in zip(edges, edges[1:]):
            net = self.before(b)-self.before(a)
            check(a < b and 0 <= net <= b-a, 'gap')
            total += net
            if b-a > 2_000_000:
                slow += b-a
                slow_net += net
                slow_n += 1
        start, end = edges[0], edges[-1]
        # Include the observed part *after* the last arrival for residual waiting.
        area2 = sum(max(0, b-max(start, a))**2-max(0, b-max(end, a))**2
                    for a, b in zip(self.starts, self.ends))
        return dict(span_ns=end-start, net_rx_ns=total, over2ms=slow_n,
                    slow_ns=slow, slow_net_rx_ns=slow_net,
                    uniform_mean_wait_ns=round(area2/(2*(end-start)), 3))


def poll_stats(actions, kicks):
    groups = defaultdict(list)
    polls = []
    for action in actions:
        prev = action['start_ns']
        for poll in action['polls']:
            a, b = poll['start_ns'], poll['end_ns']
            check(prev <= a < b <= action['end_ns'], 'poll containment')
            prev = b
            polls.append(poll)
            group = ('mixed' if poll['tx_reclaimed'] else 'rx') if poll['rx'] else (
                'tx' if poll['tx_reclaimed'] else 'neither')
            groups[group].append(b-a)
    starts = [p['start_ns'] for p in polls]
    last = 0
    for a, b in kicks:
        i = bisect_right(starts, a)-1
        check(i >= 0 and last <= a < b <= polls[i]['end_ns'], 'kick containment')
        last = b
    total = sum(p['end_ns']-p['start_ns'] for p in polls)
    return dict(poll=dist(p['end_ns']-p['start_ns'] for p in polls),
                by_nonzero_work={k: dist(v) for k, v in groups.items()},
                net_rx_outside_poll_ns=sum(a['duration_ns'] for a in actions)-total,
                kick=dist(b-a for a, b in kicks), poll_outside_kick_ns=total-sum(b-a for a,b in kicks),
                **{k: sum(p[k] for p in polls) for k in ('rx', 'refilled', 'tx_reclaimed')})


def observe(dose):
    # Loaded from the pinned candidate by the isolated decoder.
    import events
    import physical
    import periodic
    import trace
    h, rows = trace.unpack(physical.restore(dose['trace']))
    check(h['mask'] in (963, 704) and not h['lost'] and h['reason'] == h['mode'] == 1, 'capture')
    decoded = events.net_rx_actions(rows, lost=h['lost'])
    actions = decoded['actions']
    check(actions and not decoded['outside'], 'NET_RX coverage')
    edges = periodic.edges(dose['rx'])
    check(h['start'] <= edges[0] < edges[-1] <= h['end'], 'alignment')
    model = NetRx((a['start_ns'], a['end_ns']) for a in actions)
    points = trace.decisions(h, rows)
    # A restart continues the same cycle. Only take its final checkpoint.
    cycles = [p['elapsed_ns'] for p in points if not p['actual']]
    detail = None
    if h['mask'] == 963:
        kicks = [(events.decode(g, e, args)['start_ns'], ns)
                 for ns, _, g, e, args in rows if (g, e) == (1, 16)]
        detail = poll_stats(actions, kicks)
        detail['irq_entries'] = sum((g,e) == (1,9) for _,_,g,e,_ in rows)
    return dict(mask=h['mask'], events=len(rows), trace_span_ns=h['end']-h['start'],
                cycle_to_last_check=dist(cycles), checkpoints=len(points),
                restarts=len(points)-len(cycles), first_divergences=sum(p['first_change'] for p in points),
                net_rx=dist(a['duration_ns'] for a in actions), driver=detail,
                steady=model.coverage(edges))
