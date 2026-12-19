"""Summarize complete pairs of preemptirq events in a saved CPU0 trace."""
import argparse
import json
from pathlib import Path
import re
from study import percentiles, require

EVENT = re.compile(r"\[(\d+)\]\s+\S+\s+(\d+)\.(\d{6,9}):\s+(irq_disable|irq_enable):")


def summarize(lines):
    last = pending = None
    samples = []
    left = False
    for line in lines:
        if "LOST" in line:
            raise ValueError("lost events")
        if not line.strip() or line.startswith("#"):
            continue
        match = EVENT.search(line)
        require(match and int(match[1]) == 0, "expected preemptirq events only on CPU0")
        t = int(match[2]) * 10**9 + int(match[3].ljust(9, "0"))
        require(last is None or t >= last, "time reversal")
        if match[4] == "irq_disable":
            require(pending is None, "two disable events")
            pending = t
        elif last is None:
            left = True
        else:
            require(pending is not None, "two enable events")
            samples.append(t - pending)
            pending = None
        last = t
    require(samples, "no complete interval")
    return dict(pairs=len(samples), sum_ns=sum(samples), max_ns=max(samples),
                skipped_initial_enable=left, skipped_final_disable=pending is not None,
                **percentiles("irqoff", samples, "ns"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    with args.trace.open() as stream:
        print(json.dumps(summarize(stream), indent=2))
