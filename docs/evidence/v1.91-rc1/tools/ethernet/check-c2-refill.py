"""Finite model of r4/C1 work selection and proposed C2 refill credits.

A queue contains RX descriptors already ready for the CPU, slots to refill
and reclaimable TX descriptors. No MMIO, timing, link events or DMA emulation.
Run with python3 -B check-c2-refill.py. No driver or build tree required.
"""
from dataclasses import dataclass
from itertools import product


RING = 128
CREDIT = 64
TURN = 16


@dataclass(frozen=True)
class Policy:
    name: str
    tx_credit: bool
    refill_credit: bool
    terminal_refill: bool


R4 = Policy("r4", False, False, False)
C1 = Policy("C1", True, False, False)
REFILL_ONLY = Policy("r4+refill", False, True, True)
NO_TAIL = Policy("C1+credit", True, True, False)
C2 = Policy("C2", True, True, True)
POLICIES = (R4, C1, REFILL_ONLY, NO_TAIL, C2)


@dataclass
class Queue:
    ready: int = 0
    holes: int = 0
    reclaimable: int = 0
    raw_rx: bool = False

    def __post_init__(self):
        assert 0 <= self.ready <= RING - self.holes <= RING
        self.rx = bool(self.ready and not self.raw_rx)
        self.refill = bool(self.holes)
        self.tx = bool(self.reclaimable)


@dataclass
class Port:
    queues: list
    oom: bool = False
    timer: bool = False


@dataclass
class Sample:
    tx: int = 0
    rx: int = 0
    published: int = 0
    attempts: int = 0
    failures: int = 0
    calls: int = 0
    tx_calls: int = 0
    rx_calls: int = 0
    collected: int = 0
    returned: int = 0
    completed: bool = False
    tx_gated: bool = False
    refill_gated: bool = False


def poll(port, policy, budget, fail_at=None, *, recovery_turn=False):
    """Model one callback, with an optional C3 research policy on C2."""
    assert budget >= 0
    if recovery_turn and policy != C2:
        raise ValueError("a recovery turn requires C2 credits")
    out = Sample()
    queues = port.queues
    debt = sum(q.holes for q in queues)
    # The extra credit belongs to the final pass only. Use the actual debt
    # still present at that point, bounded by the debt at callback entry.
    refill_limit = CREDIT
    if port.oom:
        port.oom = port.timer = False
    if budget == 0:
        return out

    def refill(q, limit):
        assert 0 < limit <= TURN
        out.calls += 1
        for done in range(limit):
            if not q.holes:
                q.refill = False
                return done
            out.attempts += 1
            if out.attempts == fail_at:
                out.failures += 1
                port.oom = True
                return done
            q.holes -= 1
            out.published += 1
        # The r4 helper leaves the bit set on an exact turn.
        return limit

    charged = 0
    while charged < budget:
        tx_ok = not policy.tx_credit or out.tx < CREDIT
        refill_ok = not port.oom and (not policy.refill_credit or out.attempts < CREDIT)
        limit = min(TURN, budget - charged)
        # fls(queue_mask), then TX before RX before refill within a queue.
        for q in reversed(queues):
            if tx_ok and q.tx:
                out.tx_calls += 1
                quota = min(TURN, CREDIT - out.tx) if policy.tx_credit else limit
                done = min(q.reclaimable, quota)
                out.tx += done
                q.reclaimable -= done
                q.tx = done == quota
                if not policy.tx_credit:
                    charged += done
                break
            if q.rx:
                out.rx_calls += 1
                done = min(q.ready, limit)
                out.rx += done
                q.ready -= done
                q.holes += done
                q.rx = done == limit
                q.refill |= bool(done)
                charged += done
                break
            if refill_ok and q.refill:
                if policy.refill_credit:
                    refill(q, min(TURN, CREDIT - out.attempts))
                else:
                    charged += refill(q, limit)
                break
        else:
            if any(q.tx or (q.refill and not port.oom) for q in queues):
                break  # Credit blocked. Keep bits, request another poll before collect.
            out.collected += 1
            for q in queues:
                q.rx, q.raw_rx = q.raw_rx, False
            if not any(q.rx for q in queues):
                break

    if charged == budget and policy.terminal_refill:
        if recovery_turn:
            refill_limit += min(TURN, debt, sum(q.holes for q in queues))
        for q in reversed(queues):
            while q.refill and out.attempts < refill_limit and not port.oom:
                refill(q, min(TURN, refill_limit - out.attempts))

    out.tx_gated = policy.tx_credit and out.tx == CREDIT and any(q.tx for q in queues)
    out.refill_gated = (policy.refill_credit and out.attempts == refill_limit and
                        not port.oom and any(q.refill for q in queues))
    if charged == budget or out.tx_gated or out.refill_gated:
        out.returned = budget
    else:
        out.returned = charged
        out.completed = True  # Completion call only. Its result is outside this model.
        port.timer = port.oom
        assert not any(q.tx or q.rx or q.raw_rx or (q.refill and not port.oom) for q in queues)
    assert 0 <= out.rx <= charged <= out.returned <= budget
    assert charged == (out.rx + (0 if policy.tx_credit else out.tx)
                       + (0 if policy.refill_credit else out.published))
    assert not policy.tx_credit or out.tx <= CREDIT
    assert not policy.refill_credit or out.attempts <= refill_limit
    assert out.attempts == out.published + out.failures and out.failures <= 1
    after = sum(q.holes for q in queues)
    assert after == debt + out.rx - out.published
    if policy == C2:
        # At most two sets of eligible work (entry, then one raw RX snapshot).
        # Each short call retires a bit, or terminates refill on OOM.
        assert out.collected <= 2
        assert out.tx_calls <= len(queues) + CREDIT // TURN
        assert out.rx_calls <= 2 * len(queues) + (budget + TURN - 1) // TURN
        assert out.calls <= 2 * len(queues) + (refill_limit + TURN - 1) // TURN
        if not out.failures:
            assert after == max(0, debt + out.rx - refill_limit)
    assert all(0 <= q.ready <= RING - q.holes <= RING for q in queues)
    return out


def sweep():
    count = 0
    axes = (POLICIES, (1, 8, 16, 63, 64, 65, 128),
            (0, 1, 16, 63, 64, 65, 129), (0, 1, 16, 63, 64, 65, 128),
            (0, 1, 16, 63, 64, 65, 128), (None, 1, 16, 64, 65))
    for mode, budget, tx, rx, holes, fail_at in product(*axes):
        if rx + holes > RING:
            continue
        p = Port([Queue(rx, holes, tx)])
        assert poll(p, mode, 0) == Sample()
        reclaimed = received = filled = 0
        for step in range(512):
            s = poll(p, mode, budget, fail_at if step == 0 else None)
            reclaimed += s.tx
            received += s.rx
            filled += s.published
            if s.completed and not p.timer:
                break
            # A pending timer is assumed to deliver the next positive poll.
        else:
            raise AssertionError((mode, budget, tx, rx, holes, fail_at))
        assert (reclaimed, received, filled) == (tx, rx, rx + holes)
        count += 1
    return count


def controls():
    print("policy  tx  rx  refill  holes  returned  first_poll_63tx_40rx")
    for mode in POLICIES:
        p = Port([Queue(40, 0, 63)])
        s = poll(p, mode, 64)
        print(mode.name, s.tx, s.rx, s.published, p.queues[0].holes, s.returned)

    for mode in (NO_TAIL, C2):
        p = Port([Queue(128)])
        history = []
        for _ in range(2):
            s = poll(p, mode, 64)
            history.append(p.queues[0].holes)
            assert s.rx == 64 and s.returned == 64 and not s.collected
        assert history == ([0, 0] if mode == C2 else [64, 128])
        print(mode.name, "two full RX polls, holes", history)

    # Replenishing one slot for every received descriptor cannot repay old debt.
    p = Port([Queue(64, 64)])
    for _ in range(8):
        s = poll(p, C2, 64)
        assert s.rx == s.published == 64 and p.queues[0].holes == 64
        p.queues[0].ready = 64  # New DMA completions, RX work bit still set.
    print("C2 eight full polls, old holes", p.queues[0].holes)

    # Stale bit after an exact turn requires a confirmation with no allocations.
    p = Port([Queue(holes=64)])
    s = poll(p, C2, 8)
    assert s.refill_gated and s.returned == 8 and p.queues[0].holes == 0
    s = poll(p, C2, 8)
    assert s.completed and not s.attempts and s.calls == 1

    # Last allocation fails. Global OOM takes precedence over the refill gate.
    p = Port([Queue(holes=64)])
    s = poll(p, C2, 64, fail_at=64)
    assert s.published == 63 and s.attempts == 64 and not s.refill_gated
    assert p.oom and p.timer and s.completed and s.returned == 0
    assert poll(p, C2, 0) == Sample() and not p.timer and not p.oom
    assert p.queues[0].holes == 1 and p.queues[0].refill

    # If TX also blocks, a repoll precedes the timer. A second failure arms it.
    p = Port([Queue(holes=64, reclaimable=65)])
    s = poll(p, C2, 64, fail_at=1)
    assert s.tx_gated and p.oom and not p.timer and s.returned == 64
    s = poll(p, C2, 64, fail_at=1)
    assert s.completed and s.tx == 1 and p.oom and p.timer
    assert poll(p, C2, 64).published == 64

    # A failed 64th attempt can coincide with TX exhaustion. It consumes
    # credit, but OOM already blocks the port and must not itself force repoll.
    for rx in (0, 64):
        p = Port([Queue(ready=rx, holes=64, reclaimable=65)])
        s = poll(p, C2, 64, fail_at=64)
        assert s.tx_gated and s.tx == 64 and s.rx == rx and s.returned == 64
        assert s.attempts == 64 and s.published == 63 and s.failures == 1
        assert not s.refill_gated and not s.completed and p.oom and not p.timer
        assert p.queues[0].holes == 1 + rx
        assert poll(p, C2, 0) == Sample() and not p.oom and not p.timer
        s = poll(p, C2, 64, fail_at=1)
        assert s.tx == 1 and s.attempts == 1 and s.completed and p.timer
    # Zero-budget cancellation of an existing timer is inherited by C2.
    for mode in POLICIES:
        p = Port([Queue(holes=1)], oom=True, timer=True)
        assert poll(p, mode, 0) == Sample() and not p.oom and not p.timer
        assert p.queues[0].holes == 1 and p.queues[0].refill

    # All credits can be active even when queue identifiers coincide.
    p = Port([Queue(64, 64, 65)])
    s = poll(p, C2, 64)
    assert s.tx_gated and s.refill_gated and s.rx == 64 and not s.collected
    assert p.queues[0].holes == 64
    # q7 can exhaust the port's refill credit before q0. A new raw cause waits.
    p = Port([Queue(ready=1, holes=1, raw_rx=True)] + [Queue() for _ in range(6)]
             + [Queue(holes=65)])
    s = poll(p, C2, 64)
    assert s.refill_gated and not s.collected and p.queues[0].raw_rx
    assert [q.holes for q in p.queues[::7]] == [1, 1]
    s = poll(p, C2, 64)
    assert s.rx == 1 and s.published == 3 and s.completed
    # An allocation failure on q7 gates refill on q0 too.
    p = Port([Queue(holes=2), Queue(holes=3)])
    s = poll(p, C2, 64, fail_at=1)
    assert s.completed and p.timer and s.attempts == 1 and not s.published
    assert [q.holes for q in p.queues] == [2, 3]


HORIZON = 4096


def state(p):
    """Include stale software bits. The workload and budget stay constant per cycle."""
    return (p.oom, p.timer, tuple((q.ready, q.holes, q.reclaimable, q.raw_rx,
                                  q.rx, q.refill, q.tx) for q in p.queues))


def potential(p):
    return sum(q.reclaimable + 2 * q.ready + q.holes for q in p.queues)


def drain(p, budget):
    """Positive callbacks, no further arrivals, allocations always available."""
    assert budget > 0 and not p.timer
    limit = potential(p) // min(budget, CREDIT) + 1
    for i in range(1, limit + 1):
        before = potential(p)
        s = poll(p, C2, budget)
        decrease = before - potential(p)
        assert decrease == s.tx + s.rx + s.published
        if s.completed:
            assert not potential(p) and not p.oom and not p.timer
            assert not any(q.rx or q.raw_rx or q.tx or q.refill for q in p.queues)
            return i
        assert s.returned == budget and decrease >= min(budget, CREDIT)
    raise AssertionError(("drain bound", limit, state(p)))


def continuous_rx():
    # One queue. Re-present exactly B RX and 64 TX only between callbacks.
    # The driver leaves both bits set at their exact budgets.
    cases = 0
    for b in range(1, RING + 1):
        for initial in range(RING - b + 1):
            q = Queue(b, initial, CREDIT)
            p = Port([q])
            cases += 1
            if b > CREDIT:
                # The ring can only supply this many consecutive full callbacks.
                steps = (RING - initial - b) // (b - CREDIT) + 1
            elif b == CREDIT:
                steps = 2
            else:
                steps = (initial + CREDIT - b - 1) // (CREDIT - b) + 2
            if b <= CREDIT and initial in (0, CREDIT) and b in (1, 8, 63, 64):
                steps = HORIZON
            for i in range(1, steps + 1):
                assert q.ready == b and q.ready + q.holes <= RING
                before = state(p)
                s = poll(p, C2, b)
                assert (s.tx, s.rx, s.returned) == (CREDIT, b, b)
                assert q.holes == max(0, initial + i * (b - CREDIT))
                assert q.rx and q.tx and not q.ready and not q.reclaimable
                if i < steps or b <= CREDIT:
                    q.ready += b
                    q.reclaimable += CREDIT
                if i == steps and b <= CREDIT:
                    assert state(p) == before  # Same state before the next callback.
            if b > CREDIT:
                assert q.holes + b > RING
            drain(p, b)
    print("C2 full RX input, budget/debt pairs", cases, "longest sequence", HORIZON)


def retries():
    # A TX gate causes one direct repoll. Subsequent failures require the timer.
    # A retry is only delivered if the previous callback scheduled one.
    p = Port([Queue(ready=1), Queue(holes=65, reclaimable=65)])
    failures = 256
    timers = 0
    for i in range(failures):
        s = poll(p, C2, CREDIT, fail_at=1)
        assert s.attempts == s.failures == 1 and not s.published and p.oom
        if not i:
            assert s.tx_gated and not s.completed and not p.timer
            assert (s.tx, s.rx) == (CREDIT, 1)
        else:
            assert s.completed and p.timer and s.returned == 0
            assert s.tx == int(i == 1)
            p.timer = False  # Timer fires and schedules a positive-budget callback.
            timers += 1
        assert [q.holes for q in p.queues] == [1, 65]
    assert timers == failures - 1
    assert drain(p, CREDIT) == 2
    print("C2 temporary OOM", failures, "failures, 1 direct repoll,", timers,
          "timer deliveries, 2 recovery polls")

    # Failed attempts can also follow successful allocations within a call.
    p = Port([Queue(holes=128)])
    for remaining in (65, 2):
        s = poll(p, C2, CREDIT, fail_at=CREDIT)
        assert (s.attempts, s.published, s.failures) == (64, 63, 1)
        assert p.queues[0].holes == remaining and s.completed and p.timer
        p.timer = False
    assert drain(p, CREDIT) == 1


def cycles():
    # q7 wins fls every callback, including the terminal refill pass.
    low, high = Queue(1, 1), Queue(CREDIT)
    p = Port([low] + [Queue() for _ in range(6)] + [high])
    for i in range(HORIZON):
        before = state(p)
        s = poll(p, C2, CREDIT)
        assert (s.rx, s.published, s.returned) == (64, 64, 64)
        assert low.ready == low.holes == 1 and low.rx and low.refill
        assert high.rx and high.ready == high.holes == 0
        high.ready = CREDIT
        if i:
            assert state(p) == before
    assert drain(p, CREDIT) == 2

    # Compare one RX already assigned with exactly the same raw-only RX.
    for raw in (False, True):
        low, high = Queue(ready=1, raw_rx=raw), Queue(reclaimable=CREDIT)
        p = Port([low] + [Queue() for _ in range(6)] + [high])
        for i in range(HORIZON):
            before = state(p)
            s = poll(p, C2, CREDIT)
            assert s.tx == CREDIT and s.tx_gated and not s.collected
            assert s.rx == s.published == int(not raw and not i)
            assert low.raw_rx == raw and low.ready == int(raw)
            high.reclaimable += CREDIT
            if i:
                assert state(p) == before
        assert drain(p, CREDIT) == 2
    print("C2 q7 RX and TX cycles, callbacks each", HORIZON, "then 2 drain polls")


def idle():
    # Every stale-bit combination on q0 and q7 must clear in one empty callback.
    for bits in range(64):
        p = Port([Queue() for _ in range(8)])
        for i, q in enumerate((p.queues[0], p.queues[7])):
            q.rx, q.tx, q.refill = (bool(bits & (1 << (i * 3 + j))) for j in range(3))
        assert drain(p, 1) == 1
    # Stress finite mixed work at the smallest budget. Exact credit boundaries
    # can require a final empty confirmation, never an empty chain of repolls.
    for b in (1, 8, 63, 64, 65, 128):
        p = Port([Queue(ready=64, holes=64, reclaimable=512, raw_rx=bool(i % 2))
                  for i in range(8)])
        drain(p, b)
        p = Port([Queue(b, 0, CREDIT)])
        s = poll(p, C2, b)
        assert s.returned == b and not s.completed
        assert drain(p, b) == (1 if b < RING else 2)
    print("C2 empty confirmations, 64 stale-bit combinations and 6 mixed budgets")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O so invariants are checked")
    controls()
    print("Finite workloads drained:", sweep())
    continuous_rx()
    retries()
    cycles()
    idle()
