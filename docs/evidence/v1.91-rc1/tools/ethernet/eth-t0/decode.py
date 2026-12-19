"""Decode one frozen ETH-T0 capture as local JSONL (pre K5 adapter)."""
import argparse
import json
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def uint(s):
    check(s.isascii() and s.isdecimal() and int(s) < 2**64, "invalid unsigned field")
    return int(s)


def decode(text):
    header, *lines = text.splitlines()
    kind, *counts = header.split()
    check(kind in ("synthetic", "t0-v1"), "invalid capture")
    stride, seen, saved, lost, pending = map(uint, counts)
    check(stride and not pending and saved <= 256 and len(lines) == saved and
          (seen + stride - 1) // stride == saved + lost and (not lost or saved == 256),
          "incomplete capture")
    for pos, line in enumerate(lines):
        fields = line.split()
        i, budget, tx, rx, ok, failed, links = map(uint, fields[:7])
        reason = fields[7]
        accepted, begin, req, done, write, end, pair, n = map(uint, fields[8:16])
        check(i == 1 + stride * pos and tx <= 64 and ok + failed <= 64 and
              failed <= 1 and accepted <= 1 and rx + links <= budget and begin <= end,
              "bad poll sequence or credits")
        check(reason in ("write", "zero", "budget", "tx", "refill", "both") and
              (reason == "zero") == (budget == 0) and
              (reason == "budget") == (budget > 0 and rx + links == budget) and
              (reason not in ("tx", "both") or tx == 64) and
              (reason not in ("refill", "both") or ok == 64) and
              (budget or not (tx or ok or failed or n)), "invalid poll reason")
        issued = reason == "write"
        check((begin <= req <= done <= write <= end and n) if issued else
              not (req or done or write or accepted), "invalid completion")
        check(len(fields) == 16 + min(n, 2) * 5, "invalid cause count")
        last = begin
        reads = []
        for j in range(16, len(fields), 5):
            main_at, raw, main, ext_at, ext = map(uint, fields[j:j+5])
            check(last <= main_at and raw < 2**32 and ext < 2**32 and main & ~raw == 0 and
                  (main_at <= ext_at if main & 2 else not (ext_at or ext)), "invalid read")
            last = ext_at if main & 2 else main_at
            reads.append(dict(main_ns=main_at, main_raw=raw, main_masked=main,
                              ext_ns=ext_at if main & 2 else None, ext_raw=ext if main & 2 else None))
        check(last <= (req if issued else end) and
              all(r["main_masked"] for r in (reads[:-1] if issued else reads)) and
              (not issued or not reads[-1]["main_masked"]), "invalid terminal cause")
        yield dict(source_kind="modeled" if kind == "synthetic" else "physical",
                   clock="synthetic_ns" if kind == "synthetic" else "ktime_get_ns",
                   poll_id=i, budget=budget, tx_desc=tx, rx_desc=rx, refill=ok, failed=failed,
                   links=links, entry_ns=begin, reads=reads, omitted_reads=n-len(reads),
                   request_ns=req if issued else None, result_ns=done if issued else None,
                   complete_done=bool(accepted) if issued else None,
                   rearm_ns=write if issued else None, no_rearm=None if issued else reason,
                   entry_to_rearm_ns=write-begin if issued else None,
                   last_read_to_rearm_ns=write-last if issued else None, tail_ns=end,
                   clock_pair_delta_ns=pair, irq_overlap_ns=None, exit_ns=None,
                   missing_reason="IRQ overlap and external exit unobserved, EXT only on summary, "
                                  "completion and rearm only on write",
                   stride=stride, seen=seen, lost_polls=lost)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    for record in list(decode(parser.parse_args().capture.read_text())):
        print(json.dumps(record, separators=(",", ":")))
