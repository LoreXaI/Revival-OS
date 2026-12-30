"""Small independent order oracle for races that a fixed DMA delay hides."""
from itertools import product
import json


def race(order, mode, start=511, later_rx=False):
    """Previous empty decision can commit after an enqueue.
    HW moves the current pointer on fetch. OWN returns separately.
    The second END may precede the return. Notifications are level hints.
    """
    ptr = published = start
    active = timer = fetched = released = retired = False
    terminal, trace = [], []
    def service(origin):
        nonlocal active, retired
        if mode == 'naive' and published != start and not retired:
            active = True
            trace.append('enable' if ptr != published else 'redundant')
        elif not active and ptr != published:
            trace.append('enable')
            active = True
        if released and not retired:
            retired = True
            trace.append('free@' + origin)
    for step in order:
        if step == 'P':
            terminal.extend(['prepare', 'publish OWN', 'enable'])
            published = (published+1) % 512
            active = True
            timer = mode == 'timer'
        if step == 'D':
            active = False
            terminal.append('previous stop')
        if step == 'E' and mode in ('ref','naive','joint'):
            service('END')
    if later_rx:
        service('RX')
    if timer:
        service('tick')
    if active:
        fetched = True
        ptr = published
        active = False
        terminal.extend(['fetch','wire','pointer','END before OWN'])
        if mode in ('ref','naive','joint'):
            service('END')
        if timer:
            service('tick')
        assert not retired
        released = True
        terminal.append('return OWN')
        if mode in ('ref','naive','joint'):
            service('TxBuffer')
        elif timer:
            service('tick')
    timer &= not retired
    return dict(order=order,mode=mode,start=start,later_rx=later_rx,
                events=terminal,actions=trace,fetched=fetched,retired=retired,armed=timer)


def lifecycle():
    """Abstract residual timer spec. One state per port, never forced free."""
    count = 0
    for deferred, new, close, pending, at in product(
            (False,True),(False,True),('none','link','mtu','stop','remove','timeout'),
            (1,64,75,295),('before','inside','after')):
        # Enqueue and shutdown serialize via queue lock. A running callback
        # only schedules NAPI. Shutdown must join it before freeing rings.
        ports = [[pending,True,True],[1,True,True]]
        a = ports[0]
        if at == 'before' and new:
            a[0] += 1
        a[1] = False
        work = a[2] and a[0] > 0
        if at == 'inside' and new:
            a[0] += 1
            a[1] = True
        total = a[0]
        closing = close != 'none'
        if closing:
            a[2] = False
            a[1] = False
            work = False
        if work and not deferred:
            a[0] -= min(64,a[0])
        if work and a[0]:
            a[1] = True
        if not closing and at == 'after' and new:
            a[0] += 1
            a[1] = True
        if closing:
            assert not a[1] and a[0] == total
            # DMA quiescence required before disposal. No timer path here.
        else:
            assert not a[0] or a[1]
            # Once hardware progresses, even the tail with no future RX/TX
            # must finish. Allow one last empty callback.
            for _ in range(6):
                if a[1]:
                    a[0] -= min(64,a[0])
                    a[1] = a[0] > 0
            assert not a[1] and not a[0]
        assert ports[1] == [1,True,True]
        count += 1
    return count


def report():
    rows = [race(o,m,s,r) for o,m,s,r in product(
        ('PDE','DPE','DEP'),('ref','joint','naive','timer','producer'),(0,511),(False,True))]
    for a in rows:
        assert a['retired'] == (a['mode'] != 'producer')
        assert not a['armed']
        assert ('redundant' in a['actions']) == (a['mode']=='naive')
    assert not race('PDE','producer')['fetched']
    return dict(schedules=rows,lifecycle_cases=lifecycle())


if __name__ == '__main__':
    print(json.dumps(report(),sort_keys=True,separators=(',',':')))
