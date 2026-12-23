#!/usr/bin/env python3
"""Exhaust short deliveries of the two synthetic frames used by test-magnet-wire."""

from itertools import combinations
import json
from pathlib import Path
import runpy


wire = runpy.run_path(str(Path(__file__).with_name("test-magnet-wire.py")))
bitfield = wire["BITFIELD"]
hello = wire["HELLO"]


def ready(stream, ends, fixed):
    """Model only the initial BITFIELD and following valid BEP 10 hello (<=64 bytes).

    One event per delivery. Partial header bytes stay in the read buffer.
    A full buffer drives another iteration without waiting. After READ_SKIP_PIECE,
    the buffered remainder and the socket together supply the extension.
    """
    assert stream.startswith(bitfield) and len(stream) <= 64
    pending = b""
    previous = 0
    skip = None
    for end in ends:
        pending += stream[previous:end]
        previous = end
        if skip is None:
            if len(pending) < 5:
                continue
            full = len(pending) == 64
            skip = int.from_bytes(pending[:4], "big") - 1
            pending = pending[5:]
            if not full and not (fixed and len(pending) >= skip):
                continue
        consumed = min(skip, len(pending))
        pending = pending[consumed:]
        skip -= consumed
        if not skip and pending == stream[len(bitfield):]:
            return True
    return False


def main():
    for length in (56, 63, 64):
        if length == 56:
            stream = bitfield + hello
        else:
            body = {b"m": {b"ut_metadata": 3}, b"metadata_size": len(wire["INFO"]),
                    b"v": b"P" * (length - 61)}
            stream = bitfield + wire["frame"](b"\x14\x00" + wire["bencode"](body))
        assert len(stream) == length
        total = old = new = 0
        for cuts in range(3):
            for positions in combinations(range(1, length), cuts):
                arrivals = positions + (length,)
                total += 1
                old += not ready(stream, arrivals, False)
                new += not ready(stream, arrivals, True)
        assert not new and old == (0 if length == 64 else 11)
        print(json.dumps(dict(bytes=length, layouts=total, stalled_original=old, stalled_fixed=new)))


if __name__ == "__main__":
    main()
