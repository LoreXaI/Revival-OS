# SPDX-License-Identifier: GPL-3.0-or-later
"""TX-RECLAIM-01. Counterexamples on one shared ring, no performance fit."""
from dataclasses import dataclass
from itertools import product
import json

PEER = 191_971
RX = 249_920
TICK = 10_000_000
CHARGE = 65_536  # illustrative skb truesize, not payload
LENGTHS = (37, 75, 94, 107)  # ASYM-01 txdma.shape, first SKB, offset=0


def limit(size, rate=0, shift=10, pacing=False, cap=1 << 20,
          factor=0, delay_us=0):
    base = max(size * 2, rate >> shift)
    if not pacing:
        base = min(base, cap)
    return (base << factor) + ((rate * delay_us) >> 19)


@dataclass
class Socket:
    rtx: int = 2
    wmem: int = 1 + 2 * CHARGE
    throttled: bool = False
    queued: bool = False
    deferred: bool = False

    def blocked(self, bound, after_barrier=None):
        if self.wmem <= bound or self.rtx <= 1:
            return False
        self.throttled = True
        if after_barrier is not None:
            self.wmem = after_barrier
        return self.wmem > bound

    def release(self, charge, *, pure=False, ksoft=False, minimum=512):
        if charge >= self.wmem:
            raise ValueError("socket base reference")
        self.wmem -= charge
        if (pure or (ksoft and self.wmem + 1 >= minimum)
                or not self.throttled or self.queued):
            return False
        self.throttled = False
        self.queued = True
        self.wmem += 1  # reference carried to tcp_tasklet_func
        return True

    def tasklet(self, owned=False, bound=None):
        if not self.queued:
            raise ValueError("no TSQ callback")
        self.queued = False
        self.deferred = owned
        # tcp_tasklet_func calls sk_free only after tcp_tsq_handler.
        eligible = not owned and (bound is None or not self.blocked(bound))
        self.wmem -= 1
        return eligible


def passes(tails, ready, extend=False):
    """Fixed DMA-ready prefix. Extra quantum only if 64 returned no SKB."""
    if not 0 <= ready <= len(tails) or len(tails) > 512:
        raise ValueError("invalid prefix")
    pos = 0
    while True:
        end = min(ready, pos + 64)
        cap = 64
        if extend and end == pos + 64 and not any(tails[pos:end]):
            cap += 16
            end = min(ready, pos + cap)
        yield end - pos, [x for x in tails[pos:end] if x]
        if end - pos < cap:
            return
        pos = end  # work_tx persists on exact budget, even with no more data


def witness(n=75, ahead=0, policy="native", ack=None, producer=None,
            repoll=32_000, task=0, ksoft=False, owned=False):
    """Stop at first eligible send attempt. No new enqueue or subsequent stream."""
    a = Socket()
    bound = limit(CHARGE)
    if not a.blocked(bound):
        raise ValueError("fixture must start throttled")
    # B if present is fully complete. First A is complete, second A still DMA.
    tails = ([None] * (ahead - 1) + ["B"] if ahead else [])
    tails += ([None] * (n - 1) + ["A"]) * 2
    start = {"native": 0, "plus16": 0, "rx": ack, "producer": producer,
             "timer": TICK}[policy]
    events = []
    if ack is not None:
        events.append((ack, 1, "ack", None))
    if producer is not None:
        events.append((producer, 2, "producer", None))
    if start is not None:
        for i, batch in enumerate(passes(tails, ahead + n, policy == "plus16")):
            events.append((start + i * repoll, 0, "poll", batch))
    freed = attempt = cause = None
    scans = []
    while events:
        event = min(events)
        events.remove(event)
        time, _, kind, data = event
        if kind == "poll":
            scans.append(data[0])
            if "A" in data[1]:
                freed = time
                if a.release(CHARGE, ksoft=ksoft):
                    events.append((time + task, 3, "tasklet", None))
            continue
        if kind == "ack":
            a.rtx -= 1
        if kind == "tasklet":
            eligible = a.tasklet(owned, bound)
        else:
            eligible = not a.blocked(bound)
        if attempt is None and eligible:
            attempt, cause = time, kind
    return dict(polls_desc=scans, release_ns=freed, eligible_ns=attempt,
                via=cause, deferred=a.deferred)


def matrix():
    cases = {}
    for n, ahead, policy in product(LENGTHS, (0, 37),
                                    ("native", "plus16", "rx", "producer", "timer")):
        name = f"{n}/{ahead}/{policy}"
        cases[name] = {profile: witness(n, ahead, policy, **opts) for profile, opts in (
            ("quiet", {}), ("producer", dict(producer=64_000)),
            ("peer", dict(ack=PEER)), ("both", dict(ack=PEER+RX)),
            ("late", dict(ack=PEER, repoll=RX)),
            ("ksoftirqd", dict(ksoft=True)), ("owned", dict(owned=True)))}
    return dict(peer_ns=PEER, rx_ns=RX, timer_ns=TICK, truesize_B=CHARGE,
                repoll_ns=32_000, task_ns=0, cases=cases)


if __name__ == "__main__":
    print(json.dumps(matrix(), sort_keys=True, indent=2))
