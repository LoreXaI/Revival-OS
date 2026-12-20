"""Offline r4 CCM trace reduction for an isolated, digest-checked 16 MiB GET.

Read only the event/length stream produced by prepare.py's hardware-only,
guard-contention, optimized-ccm backend. Trace lengths exclude the tag on RX.
The caller supplies observed framing for this transfer, never a timed run's
estimated lengths. Only a strictly isolated trace slice may be attributed.
"""
from collections import Counter
import re

FILE_BYTES = 16 * 1024**2
MESSAGE_LIMIT = 128 * 1024
READ_OVERHEAD = 80
TX = "nas-to-client"
RX = "client-to-nas"

# shape-fallback is emitted at the shared shape gate. missing-driver is a
# setkey event. auth-rejected may follow a failed replay, not another PDU.
EVENTS = {
    "encrypt": TX, "decrypt": RX,
    "encrypt-busy-fallback": TX, "decrypt-busy-fallback": RX,
    "encrypt-transport-fallback": TX, "decrypt-transport-fallback": RX,
    "shape-fallback": None, "missing-driver": None, "auth-rejected": RX,
}
LINE = re.compile(rb"([a-z-]+) (0|[1-9][0-9]{0,9})")


def parse_trace(trace):
    """Count complete ASCII records. No rejected input is echoed or retained."""
    if isinstance(trace, str):
        trace = trace.encode("ascii")
    if not isinstance(trace, bytes) or len(trace) > 1024**2:
        raise ValueError("invalid or oversized trace")
    events = Counter()
    if trace and not trace.endswith(b"\n"):
        raise ValueError("incomplete trace record")
    for line in trace.split(b"\n")[:-1]:
        match = LINE.fullmatch(line)
        if not match:
            raise ValueError("invalid trace record")
        event, size = match[1].decode("ascii"), int(match[2])
        if (event not in EVENTS or size > 2**32-1 or
                (event == "missing-driver" and size != 0) or
                (event != "shape-fallback" and size > MESSAGE_LIMIT)):
            raise ValueError("unexpected backend event or length")
        events[event, size] += 1
    return events


def histogram(raw):
    if not isinstance(raw, dict):
        raise ValueError("expected length histogram")
    result = Counter()
    for key, n in raw.items():
        if isinstance(key, str) and re.fullmatch(r"[1-9][0-9]{0,9}", key):
            key = int(key)
        if (type(key) is not int or not 0 < key <= 2**32-1 or key in result or
                type(n) is not int or n <= 0):
            raise ValueError("invalid or duplicate histogram entry")
        result[key] = n
    return result


def reduce_get(trace, *, arm, read_cap_bytes, message_bytes_histogram, verified_bytes,
               env_verified, binary_verified, isolated, synthetic=False,
               client_message_bytes_histogram=None):
    """Return anonymous aggregates. The software arm has no positive trace.

    env_verified attests to the exact process selector (absent or afalg)
    and intended tracing. binary_verified covers worker and library identity.
    verified_bytes is the complete file length only after digest verification.
    isolated requires a fresh session, exclusive trace and no overlapping GET.
    """
    cap = read_cap_bytes
    if arm not in ("software", "afalg") or type(cap) is not int or not 1 <= cap <= FILE_BYTES:
        raise ValueError("invalid arm or READ cap")
    if (any(type(flag) is not bool for flag in (env_verified, binary_verified, isolated, synthetic))
            or type(verified_bytes) is not int or verified_bytes < 0):
        raise ValueError("invalid evidence fields")
    events = parse_trace(trace)
    wire = histogram(message_bytes_histogram)
    inbound = None if client_message_bytes_histogram is None else histogram(client_message_bytes_histogram)
    full, residue = divmod(FILE_BYTES, cap)
    expected = Counter({cap + READ_OVERHEAD: full})
    if residue:
        expected[residue + READ_OVERHEAD] = 1

    problems = []
    for ok, reason in ((env_verified, "selector_unverified"), (binary_verified, "binary_unverified"),
                       (isolated, "not_isolated"), (verified_bytes == FILE_BYTES, "incomplete_get"),
                       (wire == expected, "geometry_mismatch")):
        if not ok:
            problems.append(reason)
    if arm == "software" and events:
        problems.append("unexpected_software_trace")
    if inbound is not None and not inbound:
        problems.append("missing_client_transforms")

    success, fallback = Counter(), Counter()
    rows = []
    for (event, size), count in sorted(events.items()):
        direction = EVENTS[event]
        if event in ("missing-driver", "auth-rejected"):
            problems.append(event)
        if event == "shape-fallback" and size in expected:
            if not inbound or size in inbound:
                problems.append("ambiguous_shape_direction")
            else:
                direction = TX
        data = direction == TX and size in expected
        if data:
            (success if event == "encrypt" else fallback)[size] += count
        elif direction == TX and size >= 32768:
            # The relay includes every outgoing transform >=32 KiB.
            problems.append("unmatched_large_tx")
        rows.append(dict(event=event, direction=direction, message_bytes=size,
                         events=count, total_message_bytes=size * count,
                         data_candidate=data))

    matched = success + fallback == expected
    if arm == "afalg" and not matched:
        problems.append("trace_histogram_mismatch")
    provider = None
    if not problems:
        if arm == "software" or not success:
            provider = "nettle"
        else:
            provider = "mixed" if fallback else "cesa"
    parts = []
    for size, n in expected.items():
        parts.append(dict(part="full" if size == cap + READ_OVERHEAD else "residue",
                          message_bytes=size, expected_ops=n, wire_ops=wire[size],
                          cesa_ops=success[size], fallback_ops=fallback[size]))
    return dict(synthetic=synthetic, arm=arm, read_cap_bytes=cap, verified_bytes=verified_bytes,
                env_verified=env_verified, binary_verified=binary_verified, isolated=isolated,
                wire_matches=wire == expected, trace_matches=matched if arm == "afalg" else None,
                provider_actual=provider, provider_missing_reason=",".join(sorted(set(problems))) or None,
                evidence="environment_and_binary" if arm == "software" else "backend_and_wire",
                data_parts=parts, events=rows,
                cesa_ops=sum(success.values()), fallback_ops=sum(fallback.values()),
                cesa_message_bytes=sum(k*v for k, v in success.items()),
                fallback_message_bytes=sum(k*v for k, v in fallback.items()))
