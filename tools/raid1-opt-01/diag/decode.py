#!/usr/bin/env python3
"""Read only the RC01/1 aggregate, never a PHY-01 stream or a host-native struct."""
import hashlib
import json
from pathlib import Path
import struct
import sys

HEADER = struct.Struct("<8I4Q")
GROUP = struct.Struct("<5Q6I")
REASONS = {1: "stop", 2: "expired", 3: "read_error", 4: "mismatch",
           5: "context", 6: "full"}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def decode(data):
    require(len(data) >= HEADER.size, "short header")
    magic, abi, epoch, mode, pid, why, count, lost, begin, deadline, end, birth = HEADER.unpack_from(data)
    require(magic == 0x31304352 and abi == 1, "RC01/1")
    require(mode in (1, 2) and epoch >= 2 and epoch % 2 == mode-1, "mode or generation")
    require(why in REASONS and lost == int(why == 6), "stop reason or overflow")
    require(begin <= end <= deadline == begin+12_000_000_000, "clock bounds")
    require(end < deadline or why == 2, "expiry")
    require(count <= 256 and len(data) == 64*(count+1), "record count")
    require((count == 0 and not pid and not birth) or (count and pid and birth <= end), "worker")
    groups, prev, sums = [], begin, dict.fromkeys(
        ("elapsed_ns", "blocks", "logical_bytes", "pages", "partial", "switched", "ge_1ms"), 0)
    for i, record in enumerate(GROUP.iter_unpack(data[64:])):
        first, last, ns, lo, hi, n, size, pages, partial, cs, slow = record
        require(0 < n <= 64 and (i+1 == count or n == 64), "incomplete group")
        require(prev <= first <= last <= end and ns <= last-first, "group clock")
        require(lo <= hi and hi + (n-1)*lo <= ns <= lo + (n-1)*hi, "duration extrema")
        require(0 <= cs <= n and 0 <= slow <= n, "counts")
        require((hi >= 1_000_000) == bool(slow) and (lo >= 1_000_000) == (slow == n)
                and ns >= slow * 1_000_000, "slow blocks")
        require(size % 512 == 0 and n <= pages <= n*16 and partial <= n, "block geometry")
        require(partial*512 <= pages*4096 - size <= partial*3584, "page geometry")
        prev = last
        group = dict(zip(sums, (ns, n, size, pages, partial, cs, slow)))
        for key in sums:
            sums[key] += group[key]
        groups.append(dict(group, first_ns=first, last_ns=last, min_ns=lo, max_ns=hi))
    require(why != 6 or sums["blocks"] == 256*64, "capacity")
    return dict(sha256=hashlib.sha256(data).hexdigest(), epoch=epoch, pid=pid, birth_ns=birth,
                begin_ns=begin, end_ns=end, mode=("bracket" if mode == 2 else "comparison"),
                reason=REASONS[why], lost_at_stop=lost, totals=sums, groups=groups,
                elapsed_ms_per_mib=(sums["elapsed_ns"] * (1 << 20) / 1e6 / sums["logical_bytes"]
                                    if count else None),
                complete=bool(count and why == 1 and not lost),
                undisturbed_by_switch_counter=bool(count and not sums["switched"]))


if __name__ == "__main__":
    with Path(sys.argv[1]).open("rb") as f:
        print(json.dumps(decode(f.read(64 * 257 + 1)), indent=2, sort_keys=True))
