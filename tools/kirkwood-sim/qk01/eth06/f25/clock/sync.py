# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline bounds for one relative TCP flow seen at two observation points.

No addresses, absolute times, packet parser, fitting or deployment. Local L is
the driver clock and external E is an independent monotonic capture clock.
Never pass a socket proxy or two connections as one flow.
"""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from itertools import accumulate
from math import inf

MOD = 1 << 32
HALF = MOD // 2
PPM = 1_000_000


def check(ok, what):
    if not ok:
        raise ValueError(what)


def uint(x):
    return type(x) is int and x >= 0


class Clock:
    """Bound offset L(E)-E without assuming symmetric propagation.

    A row is [E send, L receive, L send, E receive] for the SAME exchange.
    sync_error_ns is a hard uncertainty on each one-way offset constraint
    in L units, including quantization and timestamp placement. drift_ppm
    bounds the relative clock frequency error throughout the interval.
    """
    def __init__(self, sync, drift_ppm, sync_error_ns):
        check(uint(drift_ppm) and drift_ppm < PPM and uint(sync_error_ns),
              "clock bounds")
        check(isinstance(sync, list) and len(sync) >= 2, "need bracketing exchanges")
        self.lower, self.upper = [], []
        self.ppm = drift_ppm
        last_e = last_l = -1
        for row in sync:
            check(isinstance(row, (tuple, list)) and len(row) == 4 and
                  all(map(uint, row)), "clock exchange")
            e0, l1, l2, e3 = row
            check(last_e <= e0 < e3 and last_l <= l1 <= l2, "clock order")
            last_e, last_l = e3, l2
            self.lower.append((e3, l2 - e3 - sync_error_ns))
            self.upper.append((e0, l1 - e0 + sync_error_ns))
        for t, lo in self.lower:
            for u, hi in self.upper:
                check((lo - hi) * PPM <= self.ppm * abs(t - u), "inconsistent clocks")
        self.begin, self.end = sync[0][3], sync[-1][0]
        check(self.begin < self.end, "no bracket")

    def _range(self, e):
        # Keep the continuous envelope in millionths of a nanosecond.
        lo = max(k * PPM - self.ppm * abs(e-t) for t, k in self.lower)
        hi = min(k * PPM + self.ppm * abs(e-t) for t, k in self.upper)
        return e * PPM + lo, e * PPM + hi

    def to_local(self, ns, error_ns=0):
        """Outward-rounded L bounds. No extrapolation across outer anchors."""
        check(uint(ns) and uint(error_ns), "external clock")
        a, b = ns - error_ns, ns + error_ns
        if not self.begin <= a <= b <= self.end:
            return None
        return [self._range(a)[0] // PPM, -(-self._range(b)[1] // PPM)]

    def to_external(self, ns, error_ns=0):
        """Conservative inverse E bounds, requiring an interior L interval."""
        check(uint(ns) and uint(error_ns), "local clock")
        a, b = (ns - error_ns) * PPM, (ns + error_ns) * PPM
        if a < self._range(self.begin)[1] or b > self._range(self.end)[0]:
            return None
        # Both curves are strictly increasing. Keep fractional boundary bins.
        lo, hi = self.begin, self.end
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self._range(mid)[1] <= a:
                lo = mid
            else:
                hi = mid - 1
        left = lo
        lo, hi = self.begin, self.end
        while lo < hi:
            mid = (lo + hi) // 2
            if self._range(mid)[0] >= b:
                hi = mid
            else:
                lo = mid + 1
        return [left, lo]


def _u32(n):
    return uint(n) and n < MOD


def _sack(rows):
    if rows is None:
        return None
    check(isinstance(rows, list) and all(
        isinstance(r, list) and len(r) == 2 and all(map(_u32, r))
        and 0 < (r[1] - r[0]) % MOD < HALF for r in rows), "SACK")
    return rows


def _events(rows, wire, receiver):
    """Expand only attested segmentation. No MSS heuristic or size fit."""
    check(isinstance(rows, list), "events")
    ids, last = set(), -1
    pieces, requests = [], []
    for r in rows:
        check(isinstance(r, dict) and uint(r.get("id")) and r["id"] not in ids, "event id")
        ids.add(r["id"])
        check(uint(r.get("ns")) and last <= r["ns"] and uint(r.get("error_ns")),
              "event time")
        last = r["ns"]
        kind = r.get("kind")
        check(kind in ("tx", "rx", "ack", "retrans"), "kind")
        if kind == "retrans":
            check(not wire and type(r.get("error")) is int and _u32(r.get("seq"))
                  and _u32(r.get("skb_len")) and uint(r.get("segments"))
                  and 0 < r["segments"] < 65536, "local retransmit return")
            requests.append(dict(id=r["id"], ns=last, error_ns=r["error_ns"],
                                 seq=r["seq"], skb_len=r["skb_len"], error=r["error"],
                                 segments=r["segments"], driver_id=None, wire_id=None))
            continue
        seq, end, ack = r.get("seq"), r.get("end"), r.get("ack")
        check(_u32(seq) and _u32(end) and (ack is None or _u32(ack)), "relative ranges")
        length = (end - seq) % MOD
        check(length < HALF and r.get("payload_B", length) == length and
              uint(r.get("payload_B", length)), "payload")
        if kind == "ack":
            check(not length, "ACK with data")
            kind = "tx" if receiver else "rx"
        data = (kind == "rx") == receiver
        check(bool(length) == data, "expected one data direction and reverse pure ACK")
        sack = _sack(r.get("sack"))
        gso = r.get("gso_segs")
        lengths = r.get("segments_B")
        check(gso is None or uint(gso), "GSO count")
        if lengths is not None:
            check(not wire and data and isinstance(lengths, list) and lengths
                  and sum(uint(n) and n > 0 for n in lengths) == len(lengths)
                  and sum(lengths) == length and (gso is None or max(1, gso) == len(lengths)),
                  "attested segments")
        elif data and ((not wire and gso is None) or (gso is not None and gso != 1)):
            lengths = None
        else:
            check(gso in (None, 0, 1), "aggregated ACK")
            lengths = [length]
        for j, size in enumerate(lengths or [length]):
            pieces.append(dict(id=r["id"], part=j, ns=last, error_ns=r["error_ns"],
                               kind=kind, seq=seq, end=(seq+size) % MOD, ack=ack, sack=sack,
                               known=lengths is not None))
            seq = (seq + size) % MOD
    return pieces, requests


def _delay(l, bounds, path):
    a, b = l["ns"]-l["error_ns"], l["ns"]+l["error_ns"]
    x, y = bounds
    lo, hi = (x-b, y-a) if l["kind"] == "tx" else (a-y, b-x)
    lo = max(lo, path[0])
    if path[1] is not None:
        hi = min(hi, path[1])
    return [lo, hi] if lo <= hi else None


def _window(local, path):
    lo, hi = local["ns"] - local["error_ns"], local["ns"] + local["error_ns"]
    first, last = path
    if last is None:
        last = inf
    if local["kind"] == "tx":
        return lo + first, hi + last
    return lo - last, hi - first


def _index(rows, windows):
    """Count intersecting closed intervals without a quadratic duplicate-ACK graph.

    A row belongs to its own SACK bucket and the all-options bucket. An
    unknown SACK queries all, a known SACK queries identical and unknown.
    """
    def keys(r):
        key = (r["kind"], r["seq"], r["end"], r["ack"])
        return key, None if r["sack"] is None else tuple(map(tuple,r["sack"]))

    groups = defaultdict(list)
    for i, (row, (a,b)) in enumerate(zip(rows, windows)):
        key, sack = keys(row)
        for option in (sack, "*"):
            groups[key, option].append((a,b,i))

    def sorted_edges(group, j):
        items = sorted((t[j],t[2]) for t in group)
        # When exactly one interval remains, the difference of the two
        # prefix sums gives its original index, even for coincident times.
        return [v for v,_ in items], list(accumulate((i for _,i in items),initial=0))

    tables = {k:(sorted_edges(g,0),sorted_edges(g,1)) for k,g in groups.items()}

    def query(row, window):
        key, sack = keys(row)
        count = total = 0
        for option in (("*",) if sack is None else (sack, None)):
            table = tables.get((key,option))
            if table is None:
                continue
            (starts, si), (ends, ei) = table
            i = bisect_right(starts, window[1])
            j = bisect_left(ends, window[0])
            count += i-j
            total += si[i]-ei[j]
        return count, total if count == 1 else None
    return query


def associate(sync, local, wire, *, drift_ppm, sync_error_ns, tx_path_ns, ack_path_ns,
              local_complete, wire_complete, common_basis, receiver=False):
    """Match only reciprocal singletons on a shared relative sequence basis.

    tx_path_ns is the DATA path budget (RX when receiver=True). ack_path_ns
    is the reverse path budget. Use [0, None] if only causality is known.
    Driver times must be on the causal side of capture, not completion times.
    Missing clock evidence, coverage or sequence origins disable attribution.
    """
    check(all(type(b) is bool for b in (local_complete, wire_complete, common_basis, receiver)),
          "coverage")
    for path in (tx_path_ns, ack_path_ns):
        check(isinstance(path, (list, tuple)) and len(path) == 2 and uint(path[0]) and
              (path[1] is None or (uint(path[1]) and path[0] <= path[1])), "path bounds")
    clock = None if sync is None else Clock(sync, drift_ppm, sync_error_ns)
    left, stack = _events(local, False, receiver)
    right, _ = _events(wire, True, receiver)
    bounds = [clock.to_local(w["ns"], w["error_ns"]) if clock else None for w in right]
    reasons = []
    if not common_basis:
        reasons.append("unknown_origins")
    if not local_complete or not wire_complete:
        reasons.append("incomplete")
    if not clock or None in bounds:
        reasons.append("uncalibrated")
    # Without segment boundaries or ACK offsets, a hidden candidate in that
    # direction could create a false singleton. Suppress that direction.
    blocked = {r["kind"] for r in left + right if not r["known"] or r["ack"] is None}
    if not reasons:
        windows = [_window(r, tx_path_ns if (r["kind"] == "rx") == receiver else ack_path_ns)
                   for r in left]
        right_count = _index(right,bounds)
        left_count = _index(left,windows)
    result, used = [], set()
    for i, l in enumerate(left):
        row = dict(id=l["id"], part=l["part"], kind=l["kind"], wire_id=None,
                   delay_ns=None, sack_compared=None, candidates=None)
        if reasons or l["kind"] in blocked:
            row.update(status="unidentifiable")
        else:
            count, j = right_count(l,windows[i])
            row["candidates"] = count
            if count == 0:
                row.update(status="unmatched")
            elif count != 1 or left_count(right[j],bounds[j]) != (1,i):
                row.update(status="ambiguous")
            else:
                used.add(j)
                path = tx_path_ns if (l["kind"] == "rx") == receiver else ack_path_ns
                delay = _delay(l,bounds[j],path)
                check(delay is not None, "association index mismatch")
                row.update(status="unique", wire_id=right[j]["id"], delay_ns=delay,
                           sack_compared=l["sack"] is not None and right[j]["sack"] is not None)
        result.append(row)
    return dict(schema="f25-pair-v1", receiver=receiver, reasons=reasons,
                clock=(None if clock is None else dict(drift_ppm=drift_ppm,
                    sync_error_ns=sync_error_ns, exchanges=len(sync))),
                path_bounds_ns=dict(data=list(tx_path_ns),pure_ack=list(ack_path_ns)),
                coverage=dict(common_basis=common_basis, local_complete=local_complete,
                              wire_complete=wire_complete),
                unresolved_directions=sorted(blocked), driver=result, stack_returns=stack,
                wire_unassigned=[w["id"] for j,w in enumerate(right) if j not in used],
                fit_allowed=False, recovery_cause=None)
