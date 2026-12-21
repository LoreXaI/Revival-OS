# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode a frozen F2.5 port in chronological order. No device I/O."""
import hashlib
import json
import re
from pathlib import Path
import sys

if __package__:
    from . import decode as v1
else:
    import decode as v1

ROW, COUNTERS, TAGS, MASK = v1.ROW, v1.COUNTERS, v1.TAGS, v1.MASK
require, export = v1.require, v1.export
CAPACITIES = v1.CAPACITIES + (131072, 262144, 524288)
FIELDS = v1.FIELDS | {"stop_on_retransmit"}
MAX_TOTAL = (16 << 20) // ROW.size


def validate(meta):
    require(type(meta) is dict and set(meta) == FIELDS, "metadata fields")
    require(type(meta["port"]) is int and meta["port"] in (0, 1), "port")
    require(type(meta["capacity"]) is int and meta["capacity"] in CAPACITIES, "capacity")
    require(meta["port"] == 0 or meta["capacity"] <= MAX_TOTAL//2, "port budget")
    require(type(meta["stop_on_retransmit"]) is bool and
            (meta["stop_on_retransmit"] or meta["trigger"] is False), "manual trigger")
    require(type(meta["circular"]) is bool and type(meta["trigger"]) is bool, "mode")
    require(all(type(meta[k]) is int and 0 <= meta[k] < 2**64 for k in COUNTERS),
            "counter")
    require(all(meta[k] <= MASK for k in COUNTERS), "counter overflow")
    require(type(meta["tail_remaining"]) is int and
            0 <= meta["tail_remaining"] <= (64 if meta["trigger"] else 0), "capture tail")
    require(meta["seen"] < MASK, "saturated stream")
    require(meta["saved"] == min(meta["capacity"], meta["seen"])
            and meta["seen"] == meta["saved"] + meta["lost"], "accounting")
    require(meta["errors"] == 0, "unevaluable packet")


def header(line):
    """Parse ONE frozen f25-v2 line, including its LF."""
    if isinstance(line, bytes):
        line = line.decode("ascii")
    require(isinstance(line, str) and re.fullmatch(
        r"f25-v2(?: (?:0|[1-9][0-9]{0,9})){11}\n", line), "frozen header")
    keys = ("port", "capacity", "seen", "saved", "lost", "unanchored", "errors",
            "circular", "trigger", "tail_remaining", "stop_on_retransmit")
    meta = dict(zip(keys, map(int, line.split()[1:])))
    for k in ("circular", "trigger", "stop_on_retransmit"):
        require(meta[k] in (0, 1), "header boolean")
        meta[k] = bool(meta[k])
    validate(meta)
    return meta


def headers(lines):
    """Parse the entire control file, enforcing shared state and 16 MiB total."""
    if isinstance(lines, bytes):
        lines = lines.decode("ascii")
    require(isinstance(lines,str), "ctrl type")
    parts = lines.splitlines(keepends=True)
    require(1 <= len(parts) <= 2, "bank count")
    rows = [header(line) for line in parts]
    require(all(i == row["port"] for i,row in enumerate(rows)), "bank order")
    require(sum(row["capacity"] for row in rows) <= MAX_TOTAL, "combined budget")
    for k in ("circular", "trigger", "tail_remaining", "stop_on_retransmit"):
        require(all(row[k] == rows[0][k] for row in rows), "inconsistent ctrl")
    return rows


def decode(raw, meta):
    """Return records plus boundary diagnostics; never silently repair a torn row."""
    validate(meta)
    require(isinstance(raw, bytes) and len(raw) == ROW.size * meta["saved"],
            "binary size")
    prefix = meta["lost"] if meta["circular"] else 0
    suffix = meta["lost"] - prefix
    events, pairs = [], []
    last_ns = -1
    active_poll = pending = base = None
    irq = poll = None if prefix else 0
    left_poll_unknown = True
    left_return_unknown = bool(prefix or meta["unanchored"])
    left_return = None
    rx_unknown = 0
    left_poll_end = None
    for i, (ns, pid, iid, seq, ack, length, tag) in enumerate(ROW.iter_unpack(raw)):
        kind, flags, segments = tag >> 24, (tag >> 16) & 255, tag & 65535
        require(1 <= kind <= 7, "unknown kind")
        require(last_ns <= ns, "non-monotonic clock")
        last_ns = ns
        if poll is not None:
            require(pid == (poll + (kind == 2)) & MASK, "poll progression")
            require(iid == (irq + (kind == 1)) & MASK, "IRQ progression")
        poll, irq = pid, iid
        rec = dict(id=i, ns=ns, kind=TAGS[kind], poll_id=pid, irq_id=iid)
        if kind <= 3:
            require(not (seq or ack or segments or flags), "nonzero reserved field")
            if kind == 1:
                require(length == 0, "IRQ payload")
            if kind == 2:
                require(active_poll is None, "nested poll")
                active_poll = i
                left_poll_unknown = False
                rec["budget"] = length
            if kind == 3:
                rec["work_done"] = length
                require(active_poll is not None or left_poll_unknown, "poll end without begin")
                if active_poll is None:
                    left_poll_end = i
                rec["begin_id"] = active_poll
                active_poll = None
                left_poll_unknown = False
        elif kind in (4, 5):
            require(flags & 16 and not flags & 7, "TCP flags")
            require(length <= 65535 - 40, "IPv4 payload size")
            require(kind != 4 or segments == 1, "RX before GRO")
            if base is None and not prefix:
                require(seq == ack == 0, "first relative ACK anchor")
                base = i
            rec.update(seq=seq, ack=ack, end=(seq+length)&MASK, payload_B=length,
                       flags=flags, gso_segs=segments, sack=None)
            if kind == 4:
                require(active_poll is not None or left_poll_unknown, "RX outside poll")
                rec["begin_id"] = active_poll
                if active_poll is None:
                    rx_unknown += 1
        else:
            require(base is not None or prefix, "no TCP anchor")
            require(flags <= 4 and segments > 0 and length > 0, "congestion state or segments")
            rec.update(seq=seq, skb_len=length, segments=segments, ca_state=flags)
            if kind == 6:
                require(ack == 0 and pending is None, "invalid retransmission attempt")
                pending = i
            else:
                if meta["stop_on_retransmit"]:
                    require(meta["trigger"] and
                            meta["seen"] - (prefix+i+1) <= 64 - meta["tail_remaining"],
                            "trigger tail")
                rec["error"] = ack if ack < 2**31 else ack - 2**32
                rec["attempt_id"] = pending
                if pending is None:
                    require(left_return_unknown, "return without attempt")
                    left_return = i
                else:
                    a = events[pending]
                    require((seq, length, segments) == (a["seq"], a["skb_len"], a["segments"]),
                            "retransmission identity")
                    pairs.append([pending, i])
                pending = None
            left_return_unknown = False
        events.append(rec)
    edges = dict(lost_before=prefix, lost_after=suffix, rx_without_begin=rx_unknown,
                 poll_end_without_begin=left_poll_end, open_poll=active_poll,
                 return_without_attempt=left_return, open_attempt=pending)
    return dict(schema="eth06-f25-port-v2", meta=dict(meta), sha256=hashlib.sha256(raw).hexdigest(),
                stop_mode=("manual" if not meta["stop_on_retransmit"]
                           else "unknown_at_tail_zero" if meta["trigger"] and not meta["tail_remaining"]
                           else "manual_before_tail" if meta["trigger"] else "not_triggered"),
                anchor_id=base, edges=edges, retransmit_pairs=pairs, events=events,
                fit_allowed=False, recovery_cause=None)


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[2] == "--headers":
        banks = headers(Path(sys.argv[3]).read_bytes())
        require(sys.argv[4] in ("0", "1") and int(sys.argv[4]) < len(banks), "port")
        meta = banks[int(sys.argv[4])]
    elif len(sys.argv) == 4 and sys.argv[2] == "--header":
        meta = header(Path(sys.argv[3]).read_bytes())
    elif len(sys.argv) == 3:
        meta = json.loads(Path(sys.argv[2]).read_text(), object_pairs_hook=v1._unique)
    else:
        raise SystemExit("usage: python3 -B decode_v2.py PORT.bin {PORT.json | --header LINE.txt | --headers CTRL.txt PORT}")
    validate(meta)
    with Path(sys.argv[1]).open("rb") as f:
        blob = f.read(ROW.size * meta["saved"] + 1)
    json.dump(decode(blob, meta), sys.stdout, sort_keys=True)
    print()
