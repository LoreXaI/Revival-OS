# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode a frozen F2.5 port in chronological order. No device I/O."""
import hashlib
import json
import re
from pathlib import Path
import struct
import sys

ROW = struct.Struct("<Q6I")
CAPACITIES = (4096, 16384, 32768, 65536)
COUNTERS = ("seen", "saved", "lost", "unanchored", "errors")
FIELDS = {*COUNTERS, "port", "capacity", "trigger", "circular", "tail_remaining"}
TAGS = ("", "irq", "poll_begin", "poll_end", "rx", "tx",
        "retransmit_attempt", "retransmit_return")
MASK = (1 << 32) - 1


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(meta):
    require(type(meta) is dict and set(meta) == FIELDS, "metadata fields")
    require(type(meta["port"]) is int and meta["port"] in (0, 1), "port")
    require(type(meta["capacity"]) is int and meta["capacity"] in CAPACITIES, "capacity")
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
    """Parse ONE frozen f25-v1 line, including its LF."""
    if isinstance(line, bytes):
        line = line.decode("ascii")
    require(isinstance(line, str) and re.fullmatch(
        r"f25-v1(?: (?:0|[1-9][0-9]{0,9})){10}\n", line), "frozen header")
    keys = ("port", "capacity", "seen", "saved", "lost", "unanchored", "errors",
            "circular", "trigger", "tail_remaining")
    meta = dict(zip(keys, map(int, line.split()[1:])))
    for k in ("circular", "trigger"):
        require(meta[k] in (0, 1), "header boolean")
        meta[k] = bool(meta[k])
    validate(meta)
    return meta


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
                require(meta["trigger"] and meta["seen"] - (prefix+i+1) <= 64 - meta["tail_remaining"],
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
    return dict(schema="eth06-f25-port-v1", meta=dict(meta), sha256=hashlib.sha256(raw).hexdigest(),
                stop_mode=("unknown_at_tail_zero" if meta["trigger"] and not meta["tail_remaining"]
                           else "manual_before_tail" if meta["trigger"] else "not_triggered"),
                anchor_id=base, edges=edges, retransmit_pairs=pairs, events=events,
                fit_allowed=False, recovery_cause=None)


def export(report, *, receiver, error_ns):
    """One-way transfer projection. Retain the decoder report for other events.

    seq/ack are already relative. Never interpret skb_len as payload length.
    """
    require(type(receiver) is bool and type(error_ns) is int and error_ns >= 0, "profile")
    out, omitted = [], []
    for r in report["events"]:
        base = dict(id=r["id"], ns=r["ns"], error_ns=error_ns)
        if r["kind"] in ("rx", "tx"):
            if bool(r["payload_B"]) != ((r["kind"] == "rx") == receiver):
                omitted.append(r["id"])
                continue
            out.append(dict(base, **{k:r[k] for k in
                ("kind","seq","ack","end","payload_B","gso_segs","sack")}))
        elif r["kind"] == "retransmit_return":
            out.append(dict(base, kind="retrans", seq=r["seq"], skb_len=r["skb_len"],
                            segments=r["segments"], error=r["error"]))
    m = report["meta"]
    complete = not (m["lost"] or m["unanchored"] or m["errors"]
                    or report["edges"]["open_attempt"] is not None
                    or report["edges"]["return_without_attempt"] is not None)
    return dict(local=out, omitted_ids=omitted, local_complete=complete)


def _unique(items):
    result = dict(items)
    require(len(items)==len(result), "duplicate metadata key")
    return result


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[2] == "--header":
        meta = header(Path(sys.argv[3]).read_bytes())
    elif len(sys.argv) == 3:
        meta = json.loads(Path(sys.argv[2]).read_text(), object_pairs_hook=_unique)
    else:
        raise SystemExit("usage: python3 -B decode.py PORT.bin {PORT.json | --header LINE.txt}")
    validate(meta)
    with Path(sys.argv[1]).open("rb") as f:
        blob = f.read(ROW.size * meta["saved"] + 1)
    print(json.dumps(decode(blob, meta), sort_keys=True))
