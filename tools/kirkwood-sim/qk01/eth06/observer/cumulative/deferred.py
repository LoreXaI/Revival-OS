# SPDX-License-Identifier: GPL-2.0-or-later
"""Review deferred checks of 49 MiB zero-filled RAM GETs on one PC clock.

The caller authenticates manifests and independently checks the channel, guards,
clocks, file identities and service rules. This module never starts an observer,
renews a lease, reopens a file or changes the historical APP-v2 protocol.
"""
import re

SIZE = 49 * 2**20
ZERO = "aad1a238b705cba837f47119f42a40f58d4271ebc33fff0be04eed37bc908c62"
SHAPE = (8 * 2**20,) * 6 + (2**20,)


def _positive(value):
    return type(value) is int and 0 < value < 2**63


def _identity(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def progress(index, sinks, end_ns, closed_ns, size, previous_ns):
    """Provisional progress only. Sinks are ordered by file offset, not recv."""
    if (not _positive(index) or index > 5 or type(sinks) is not list
            or len(sinks) != len(SHAPE) or type(size) is not int or size != SIZE
            or not _positive(end_ns) or not _positive(closed_ns) or closed_ns < end_ns
            or type(previous_ns) is not int or previous_ns < 0):
        raise ValueError("incomplete GET")
    stamp = previous_ns
    offset = 0
    frames = [f"B {index}"]
    for row, length in zip(sinks, SHAPE):
        if (type(row) is not dict or type(row.get("offset")) is not int
                or row["offset"] != offset or type(row.get("result")) is not int
                or row["result"] != length or not _positive(row.get("sink_ns"))
                or not stamp < row["sink_ns"] <= end_ns):
            raise ValueError("unexpected sink")
        offset += length
        stamp = row["sink_ns"]
        frames.append(f"P {index} {offset}")
    frames.append(f"OK {index}")
    return frames


def verdict(profile, files, *, terminal_ns, custody_ok, service_ok):
    """Reduce ordered file receipts, including incomplete and failed runs.

    terminal_ns is the PC high-water mark after remote cleanup and independent
    confirmation, including EOF/reap. None means that readback is still barred.
    custody_ok includes nominal before/after, posts, strict timing and cleanup;
    service_ok covers the separate admission rules of the requested profile.
    File identities are stable private tokens derived from the same device and
    inode before and after readback. Missing evidence never implies success.
    """
    dose = {"diagnostic": 1, "worker": 5}[profile]
    if (type(files) is not list or len(files) > dose or type(custody_ok) is not bool
            or type(service_ok) is not bool
            or (terminal_ns is not None and not _positive(terminal_ns))):
        raise ValueError("invalid review inputs")
    previous = 0
    seen = set()
    outcomes = []
    for index, row in enumerate(files, 1):
        if type(row) is not dict or type(row.get("index")) is not int or row["index"] != index:
            raise ValueError("GET order")
        identity = row.get("identity")
        closed = row.get("closed_ns")
        if (not _identity(identity) or identity in seen or not _positive(closed)
                or closed <= previous or (terminal_ns is not None and closed >= terminal_ns)):
            raise ValueError("file identity or close time")
        seen.add(identity)
        previous = closed
        check = row.get("readback")
        if type(row.get("size")) is not int or row["size"] != SIZE:
            status = "wrong_size"
        elif check is None:
            status = "pending"
        elif (type(check) is not dict or check.get("identity") != identity
              or check.get("stable") is not True or not _identity(check.get("sha256"))
              or type(check.get("bytes")) is not int or check["bytes"] != SIZE):
            status = "unverified"
        else:
            status = "match" if check["sha256"] == ZERO else "mismatch"
        if check is not None:
            if (terminal_ns is None or type(check) is not dict
                    or not _positive(check.get("begin_ns")) or not _positive(check.get("end_ns"))
                    or not terminal_ns < check["begin_ns"] < check["end_ns"]):
                raise ValueError("readback outside postflight")
        outcomes.append(status)
    integrity = len(outcomes) == dose and all(s == "match" for s in outcomes)
    custody = custody_ok and terminal_ns is not None
    valid = integrity and custody and service_ok
    return dict(gets=outcomes, integrity_verified=integrity, custody_verified=custody,
                diagnostic_accepted=profile == "diagnostic" and valid,
                worker_arm_eligible=profile == "worker" and valid, fit_allowed=False)
