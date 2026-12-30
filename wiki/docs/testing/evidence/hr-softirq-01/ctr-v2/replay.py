"""Recompute the GE0 encrypted read and reject malformed delivery sequences."""
import json
from pathlib import Path


def replay(row):
    pos = stamp = 0
    sizes = [8 * 2**20] * 6 + [2**20]
    if row["start_ns"] != 0 or len(row["reads"]) != len(sizes):
        raise ValueError("window")
    for (offset, length, submit, receive, delivered), size in zip(row["reads"], sizes):
        if (offset, length) != (pos, size) or not stamp < submit <= receive <= delivered:
            raise ValueError("offset, length or time")
        pos += length
        stamp = delivered
    lo, hi = row["cesa_irq"]
    if not (stamp <= row["end_ns"] and hi > lo >= 0 and
            row["verified_after_close"] is True and row["independent_post"] is True):
        raise ValueError("closure or provider")
    return pos, pos * 10**9 / (2**20 * row["end_ns"]), hi - lo


if __name__ == "__main__":
    data = json.loads(Path(__file__).with_name("transfer.json").read_bytes())
    print("%d B, %.3f MiB/s, IRQ +%d" % replay(data))
    for delta in [{"reads": data["reads"][:-1]}, {"reads": data["reads"][::-1]},
                  {"independent_post": False}, {"verified_after_close": False},
                  {"cesa_irq": [1, 1]}, {"end_ns": 1}]:
        try:
            replay({**data, **delta})
        except ValueError:
            continue
        raise RuntimeError("accepted invalid trial")
