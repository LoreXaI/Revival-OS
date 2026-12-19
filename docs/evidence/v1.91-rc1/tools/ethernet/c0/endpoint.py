"""Validate the ethtool counter schema at both ends of a bench window."""

import re

from overlay import FIELDS

RECEIVE = {"rx_discard", "rx_overrun"}
C0 = {"c0_" + field for field in FIELDS}


def parse_ethtool(lines, enabled):
    expected = RECEIVE | (C0 if enabled else set())
    values = {}
    for line in lines:
        match = re.fullmatch(r"\s*([a-z0-9_]+):\s*([0-9]+)\s*", line)
        if match is None:
            raise ValueError(f"malformed ethtool counter: {line!r}")
        name, raw_value = match.groups()
        if name not in expected or name in values:
            raise ValueError(f"unexpected or duplicate ethtool counter: {name}")
        value = int(raw_value)
        if value >= 1 << 64:
            raise ValueError(f"ethtool counter exceeds u64: {name}")
        values[name] = value
    missing = expected - values.keys()
    if missing:
        raise ValueError(f"missing ethtool counters: {', '.join(sorted(missing))}")
    if enabled and values["c0_irq_snapshots"] != 0:
        raise ValueError("the comparison requires C0 base with snapshots disabled")
    return values


def c0_delta(before, after):
    delta = {name: after[name] - before[name] for name in sorted(C0)}
    if min(delta.values()) < 0:
        raise ValueError("C0 counters regressed within a bench window")
    return delta
