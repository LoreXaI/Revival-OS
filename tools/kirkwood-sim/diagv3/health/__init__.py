# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only reference decision for a stable, healthy-looking two-way mirror."""
import re

FLAGS = "in_sync,write_error,want_replacement"
LIVE = "".join(f"{n} 128\n" for n in range(32768, 34688, 128))
REOPEN = "32768 512\n33280 512\n33792 512\n34304 384\n"


def ranges(*sources):
    """Union in 512 B sectors. None denotes missing or untrusted input."""
    spans = []
    for source in sources:
        if source is None or len(source) >= 4096:
            raise ValueError("unreadable or possibly truncated")
        for line in source.splitlines(keepends=True):
            if not re.fullmatch(r"[0-9]+ [1-9][0-9]*\n", line):
                raise ValueError("bad range")
            start, count = map(int, line.split())
            if start + count > 2**64:
                raise ValueError("overflow")
            spans.append((start, start + count))
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    return merged


def proposed(*members):
    if len(members) != 2:
        raise ValueError("two members required")
    evidence = []
    for state, bad, pending in members:
        flags = set((state or "").split(","))
        try:
            spans = ranges(bad, pending)
        except ValueError:
            spans = None
        signal = bool(bad or pending or flags & {"write_error", "want_replacement", "faulty"})
        evidence.append(dict(ranges=spans, signal=signal,
                             clear=state == "in_sync" and spans == []))
    clear = all(m["clear"] for m in evidence)
    return dict(members=evidence, no_member_veto=clear,
                redundancy="at_risk" if any(m["signal"] for m in evidence)
                else "nominal" if clear else "unknown", integrity="unverified")
