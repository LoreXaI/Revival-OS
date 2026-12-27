# SPDX-License-Identifier: GPL-3.0-or-later
"""One resumable mv643xx callback. The caller owns CPU time and IRQ visibility."""

from devices.mac import REFILL, TURN, _count


def _collect(mac, delta):
    """Snapshot MAIN first. Only MAIN.EXT authorizes a later EXT read."""
    delta["collections"] += 1
    rx = mac.raw_rx
    extended = mac.ext or mac.raw_tx
    if mac.ext:
        # A transient empty summary is sampled once, not ACKed as a TX bit.
        mac.ext = mac.persistent
    yield "read_main", 0
    yield "collect", 1
    if not (rx or extended):
        return False

    tx = False
    if extended:
        tx = mac.raw_tx
        mac.empty_ext += int(not tx)
        yield "read_ext", 0

    # Only the observed bits are acknowledged. A second edge on a bit still
    # asserted coalesces with it. Ring contents are independent of these ACKs.
    if rx:
        mac.raw_rx = False
        mac.work_rx = True
        delta["rx_ack"] += 1
    if tx:
        mac.raw_tx = False
        mac.work_tx = True
    yield "update_work", 0
    return True


def _refill(mac, delta, limit, fail_at, map_error_at):
    """The failed slot counts as an attempt but is never published to DMA."""
    delta["refill_calls"] += 1
    wanted = min(limit, mac.holes)
    if not wanted:
        mac.work_refill = False
        return
    base = delta["attempts"]
    failure = min((pos for pos in (fail_at, map_error_at)
                   if pos is not None and base < pos <= base + wanted), default=None)
    attempts = wanted if failure is None else failure - base
    yield "refill_attempt", attempts
    delta["attempts"] += attempts
    valid = attempts - int(failure is not None)
    if valid:
        yield "refill_publish", valid
        mac.holes -= valid
        delta["refill"] += valid
    if failure is not None:
        mac.oom = True
        delta["alloc_errors" if failure == fail_at else "map_errors"] += 1
    elif valid < limit:
        mac.work_refill = False


def poll_steps(mac, budget=64, *, fail_at=None, map_error_at=None, conditional=False):
    """Yield (operation, units) before service. Return the Mac.poll delta.

    Resume only after those units of CPU service. Zero-unit markers identify
    transitions that have just happened. Stopping iteration early leaves the
    in-flight callback unfinished. No physical line timings are inferred.
    """
    _count(budget)
    for pos in (fail_at, map_error_at):
        if pos is not None and not _count(pos):
            raise ValueError("fault indices start at one")
    if not mac.scheduled or mac.stalled:
        raise RuntimeError("no runnable NAPI callback")
    drops = mac.tx_drops + mac.rx_drops
    d = dict(tx=0, rx=0, refill=0, attempts=0, complete=0, completed=0,
             rearm=0, drops=drops - mac._reported, returned=0, stalled=0,
             tx_calls=0, rx_calls=0, refill_calls=0, collections=0,
             rx_ack=0, alloc_errors=0, map_errors=0)
    mac._reported = drops
    mac.oom = mac.timer = False
    debt = min(TURN, mac.holes) if mac.stage == "c3" else 0
    separate_tx = mac.stage != "r4"
    separate_refill = mac.stage in ("c2", "c3")
    yield "poll_base", 1
    charged = 0

    while charged < budget:
        left = budget - charged
        tx_left = mac.tx_credit - d["tx"] if separate_tx else left
        refill_left = REFILL - d["attempts"] if separate_refill else left
        if mac.work_tx and tx_left:
            quota = min(TURN, tx_left)
            d["tx_calls"] += 1
            yield "tx_lock", 1
            done = min(quota, mac.tx)
            if done:
                yield "tx_desc", done
                mac.tx -= done
                d["tx"] += done
            mac.work_tx = done == quota
        elif mac.work_rx:
            quota = min(TURN, left)
            d["rx_calls"] += 1
            done = min(quota, mac.rx)
            if done:
                yield "rx_frame", done
                mac.rx -= done
                mac.holes += done
                mac.work_refill = True
                d["rx"] += done
            mac.work_rx = done == quota
        elif mac.work_refill and not mac.oom and refill_left:
            yield from _refill(mac, d, min(TURN, refill_left), fail_at, map_error_at)
        elif mac.work_tx or (mac.work_refill and not mac.oom):
            # C1 TX and C2 refill exhaustion request a repoll before reading MAIN.
            d["returned"] = budget
            yield "exit", 0
            return d
        else:
            if not (yield from _collect(mac, d)):
                break
            # A newly arrived raw bit can still yield work on the next read.
            if mac.persistent and not (mac.work_tx or mac.work_rx or mac.raw_tx or mac.raw_rx):
                mac.stalled = True
                d["stalled"] = 1
                return d
        charged = d["rx"]
        if not separate_tx:
            charged += d["tx"]
        if not separate_refill:
            charged += d["refill"]

    if budget and charged == budget and separate_refill:
        limit = REFILL + (debt if d["rx"] else 0)
        while mac.work_refill and not mac.oom and d["attempts"] < limit:
            yield from _refill(mac, d, min(TURN, limit - d["attempts"]), fail_at, map_error_at)

    d["returned"] = charged
    if charged < budget:
        mac.timer = mac.oom
        d["complete"] = 1
        yield "complete_request", 0
        d["completed"] = int(not mac.missed)
        mac.scheduled, mac.missed = mac.missed, False
        yield ("complete_accept" if d["completed"] else "complete_missed"), 0
        # F6 only. Leave the mask in place for the already scheduled repoll.
        if conditional and not d["completed"]:
            yield "exit", 0
            return d
        # The driver writes INT_MASK even on NAPI MISSED. Hardware visibility
        # and Orion delivery are separate events supplied by the integrator.
        yield "rearm", 1
        mac.masked = False
        d["rearm"] = 1
        yield "write_mask", 0
    yield "exit", 0
    return d
