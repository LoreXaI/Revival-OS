# SPDX-License-Identifier: GPL-3.0-or-later
"""Packet slots at 1 Gb/s. Explicit queue contracts, no fitted switch or TCP."""

from collections import Counter, deque
from dataclasses import dataclass, field

SLOT_NS = 1538 * 8
PERIOD = 160
N = 16
FRAMES = 46
TOTAL = FRAMES * N
QUANTA = 192


def resolve(local, peer):
    """Bits 1=Pause and 2=Asym_Pause. Return MAC permissions RX, TX."""
    if local & peer & 1:
        return True, True
    if local & peer & 2:
        return bool(local & 1), bool(peer & 1)
    return False, False


@dataclass
class Gate:
    # Pair ordered upstream -> downstream. Only downstream pressure is injected.
    mode: str
    until: int = 0
    refresh: int = 0
    stops: list = field(default_factory=list)
    sent: int = 0
    honored: int = 0

    def __post_init__(self):
        a, b = {
            "off": (0, 0),
            "sym": (1, 1),
            "asym": (3, 2),
            "reverse": (2, 3),
            "ignore": (1, 1),
        }[self.mode]
        self.advertised = [a, b]
        self.permissions = [resolve(a, b), resolve(b, a)]

    def blocked(self, t, occupied, capacity):
        # Arrival already accounted for. The next launch can be blocked immediately.
        if (
            occupied >= capacity - 2
            and t * SLOT_NS >= self.refresh
            and self.permissions[1][1]
        ):
            self.sent += 1
            self.refresh = t * SLOT_NS + QUANTA * 512
            if self.permissions[0][0] and self.mode != "ignore":
                self.honored += 1
                self.until = t * SLOT_NS + QUANTA * 512
                self.stops.append([t, (self.until + SLOT_NS - 1) // SLOT_NS])
        return t * SLOT_NS < self.until

    def summary(self):
        return {
            "mode": self.mode,
            "advert": self.advertised,
            "rx_tx": self.permissions,
            "sent": self.sent,
            "honored": self.honored,
            "stop_resume_slots": self.stops[:3],
            "blocked_slots": sum(b - a for a, b in self.stops),
        }


def run(
    *,
    route="solo",
    phase=0,
    burst=40,
    depth=8,
    output=1,
    rx=1,
    up="off",
    down="off",
    reader=0,
):
    """Store-and-forward. Output/rx service every k slots, bounded ring then TCP.

    A train occupies 46 slots including a padded last slot. x denotes unrelated
    traffic, p a separate ingress to the PC, both excluded from TCP under test.
    """
    if route not in (
        "direct",
        "solo",
        "shared",
        "other",
        "independent",
        "wan",
        "local",
    ):
        raise ValueError(route)
    if (
        depth < 4
        or min(output, rx, burst) < 1
        or phase < 0
        or phase + burst * (3 if route == "wan" else 1) > PERIOD
    ):
        raise ValueError("geometry")
    direct = route == "direct"
    source, port, ring = deque(), deque(), deque()
    uplink, downlink = Gate(up), Gate(down)
    stats = Counter(
        copies=0,
        ring_data=0,
        port_data=0,
        stack_data=0,
        foreign=0,
        other_nic=0,
        port_x=0,
        ring_x=0,
        elsewhere=0,
        x_done=0,
    )
    first = {}
    # One timestamp per segment before any repair, None means not processed.
    tcp = [None] * TOTAL
    ring_capacity = 8
    frontier = 0

    def loss(where, i, t):
        stats[where + ("_x" if i < 0 else "_data")] += 1
        if i >= 0:
            first.setdefault("loss", [where, t, i])

    def push(q, limit, i, birth, t, where):
        if len(q) >= limit:
            loss(where, i, t)
        else:
            q.append((i, birth))

    # A previous slot can be in flight on each link.
    to_port = None
    to_pc = None
    for t in range(PERIOD * N + TOTAL * 12):
        block, slot = divmod(t, PERIOD)
        if block < N and slot < FRAMES:
            source.append((block * FRAMES + slot, t))
        cross = slot - phase
        stride = 3 if route == "wan" else 1
        extra = block < N and 0 <= cross < burst * stride and cross % stride == 0
        # The ring frees one slot prior to accepting arrivals.
        if ring and t % rx == 0:
            i, b = ring.popleft()
            if i >= 0:
                if route == "local" and i % FRAMES == 6:
                    loss("stack", i, t)
                else:
                    tcp[i] = t
                    stats["tcp"] += 1
                    stats["max_latency"] = max(stats["max_latency"], t - b)
                    if i > frontier:
                        first.setdefault("gap", [t, frontier, i])
                    while frontier < TOTAL and tcp[frontier] is not None:
                        frontier += 1
            else:
                stats["x_done"] += 1
                stats["x_max_delay"] = max(stats["x_max_delay"], t - b)
        if extra and route == "independent":
            push(ring, ring_capacity, -1, t, t, "ring")
            stats["other_nic"] += 1
        if to_pc is not None:
            i, b = to_pc
            stats["nic"] += 1
            if i < 0:
                stats["foreign"] += 1
                first.setdefault("foreign", t)
            push(ring, ring_capacity, i, b, t, "ring")
            to_pc = None
        stop = downlink.blocked(t, len(ring), ring_capacity)
        if not direct:
            if port and not stop and t % output == 0:
                to_pc = port.popleft()
            if extra and route in ("shared", "wan"):
                push(port, depth, -1, t, t, "port")
            elif extra and route == "other":
                stats["elsewhere"] += 1
            if to_port is not None:
                push(port, depth, *to_port, t, "port")
                to_port = None
            if not uplink.blocked(t, len(port), depth) and source:
                to_port = source.popleft()
        elif source and not stop:
            to_pc = source.popleft()
        for name, q in (("ring", ring), ("port", port), ("source", source)):
            stats[name + "_peak"] = max(stats[name + "_peak"], len(q))
        if t >= PERIOD * N - 1 and not (source or port or ring or to_port or to_pc):
            break
    else:
        raise ValueError("drain")
    if (
        stats["nic"] - stats["foreign"] != TOTAL - stats["port_data"]
        or stats["foreign"] + stats["other_nic"] != stats["x_done"] + stats["ring_x"]
    ):
        raise ValueError("interface balance")
    missing = [i for i, v in enumerate(tcp) if v is None]
    if len(missing) != sum(stats[k + "_data"] for k in ("port", "ring", "stack")):
        raise ValueError("data balance")
    # Counterfactual upper layer: one successful replacement per missing segment
    # after drain, no attempt to predict Linux's recovery time or packet budget.
    ack = last = 0
    intervals = []
    for i, arrived in enumerate(tcp):
        ack = max(ack, arrived if arrived is not None else t + 1 + stats["copies"])
        if arrived is None:
            stats["copies"] += 1
        if (i + 1) % FRAMES == 0:
            delivery = max(last, ack, i // FRAMES * PERIOD + reader)
            intervals.append(delivery - last)
            last = delivery
    extra_in = N * burst if route in ("shared", "other", "independent", "wan") else 0
    if extra_in != sum(stats[k] for k in ("elsewhere", "x_done", "ring_x", "port_x")):
        raise ValueError("cross balance")
    if (
        stats["nic"] - stats["tcp"]
        != stats["foreign"] + stats["ring_data"] + stats["stack_data"]
    ):
        raise ValueError("residual")
    return {
        "first_delivery_slot": intervals[0],
        "max_next_slots": max(intervals[1:]),
        "tcp_slots": tcp,
        "first": first,
        "counts": dict(stats),
        "offered_other": extra_in,
        "R": stats["nic"] - stats["tcp"],
        "unacked_before_repair": TOTAL - frontier,
        "first_missed": missing[:12],
        "ack_end_slot": ack,
        "max_delivery_interval_slots": max(intervals),
        "delivery_end_slot": last,
        "up": uplink.summary(),
        "down": downlink.summary(),
    }


def report():
    cases = {
        "direct": {"route": "direct"},
        "solo": {},
        "same": {"route": "shared"},
        "phase": {"route": "shared", "phase": 60},
        "split": {"route": "other"},
        "WAN_example": {"route": "wan", "burst": 16},
        "other_ingress": {"route": "independent"},
        "post_NIC": {"route": "local"},
        "reader_only": {"reader": 120},
        "slow_output": {"output": 2},
        "slow_output_up": {"output": 2, "up": "asym"},
        "slow_direct": {"route": "direct", "rx": 2, "down": "sym"},
        "slow_rx": {"rx": 2},
        "shift_loss": {"rx": 2, "down": "sym"},
        "both": {"rx": 2, "down": "sym", "up": "sym"},
        "asymmetric": {"rx": 2, "down": "asym", "up": "asym"},
        "opposite": {"rx": 2, "down": "reverse", "up": "reverse"},
        "disabled_mac": {"rx": 2, "down": "ignore", "up": "ignore"},
        "wide": {"rx": 2, "depth": 64},
        "wide_pause": {"rx": 2, "depth": 64, "down": "sym"},
        "interference": {"route": "shared", "rx": 2, "depth": 96, "down": "sym"},
        "interference_off": {"route": "shared", "rx": 2, "depth": 96},
    }
    sweep = []
    for depth in (4, 8, 16, 32, 64):
        for burst in (4, 16, 40):
            for phase in (0, 20, 40, 60):
                r = run(route="shared", phase=phase, depth=depth, burst=burst)
                sweep.append(
                    [
                        depth,
                        burst,
                        phase,
                        r["counts"].get("port_data", 0),
                        r["R"],
                        r["counts"]["port_peak"],
                    ]
                )
    results = {k: dict(parameters=v, **run(**v)) for k, v in cases.items()}
    for a, b in (
        ("slow_rx", "both"),
        ("wide", "wide_pause"),
        ("slow_output", "slow_output_up"),
    ):
        pairs = [
            y - x
            for x, y in zip(
                results[a]["tcp_slots"], results[b]["tcp_slots"], strict=True
            )
            if x is not None and y is not None
        ]
        results[b]["common"] = {
            "reference": a,
            "count": len(pairs),
            "later": sum(x > 0 for x in pairs),
            "max_delay": max(pairs),
            "mean_delay": sum(pairs) / len(pairs),
        }
    for result in results.values():
        del result["tcp_slots"]
    return {
        "slot_ns": SLOT_NS,
        "quanta": QUANTA,
        "period": PERIOD,
        "blocks": N,
        "cases": results,
        "sweep_fields": ["capacity", "burst", "phase", "port_data_loss", "R", "peak"],
        "sweep": sweep,
    }
