#!/usr/bin/env python3
"""Compare modeled poll work and operations counted in the r4/C1 ring fixture."""

import argparse
from collections import deque
from contextlib import redirect_stdout
import csv
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
MODEL = runpy.run_path(str(HERE / "check-c2-refill.py"))
FIELDS = (
    "scope", "workload", "variant", "polls", "mmio_reads", "mmio_writes",
    "tx_queue_locks", "main_rearms", "completion_requests", "collections",
    "alloc_attempts", "rx_offered", "rx_admitted", "tx_reclaimed", "rx_processed", "refill_published",
    "peak_tx_rx", "peak_work", "max_service_wait_polls",
    "oldest_pending_polls", "pending_at_end", "holes_at_end", "first_no_holes_poll",
    "first_rx_ack_poll",
)


class Arrivals:
    """Track age by item in one synthetic queue, including its initial debt."""

    def __init__(self, tx, rx, holes):
        self.tx = deque([0] * tx)
        self.rx = deque([0] * rx)
        self.holes = deque([0] * holes)
        self.max_wait = 0

    def consume(self, queue, count, tick):
        for _ in range(count):
            self.max_wait = max(self.max_wait, tick - queue.popleft())

    def record(self, sample, tick):
        self.consume(self.tx, sample.tx, tick)
        self.consume(self.rx, sample.rx, tick)
        self.holes.extend([tick] * sample.rx)
        self.consume(self.holes, sample.published, tick)

    def oldest(self, tick):
        return max((tick - q[0] for q in (self.tx, self.rx, self.holes) if q),
                   default=None)


def modeled(case, mode, debt, *, recover=False):
    name, tx, rx, raw, extra_tx, extra_rx, failures, horizon = case
    queue = MODEL["Queue"](ready=rx, holes=debt, reclaimable=tx, raw_rx=raw)
    port = MODEL["Port"]([queue])
    arrivals = Arrivals(tx, rx, debt)
    totals = dict(tx=0, rx=0, published=0, attempts=0, completed=0, collected=0)
    peak_rx_tx = peak_work = 0
    rx_offered = rx_admitted = rx
    first_no_holes = None
    for tick in range(1, horizon + 1):
        sample = MODEL["poll"](port, mode, 64, fail_at=1 if tick <= failures else None,
                               recovery_turn=recover)
        arrivals.record(sample, tick)
        for name_key in totals:
            totals[name_key] += getattr(sample, name_key)
        peak_rx_tx = max(peak_rx_tx, sample.tx + sample.rx)
        peak_work = max(peak_work, sample.tx + sample.rx + sample.attempts)
        if debt and first_no_holes is None and not queue.holes:
            first_no_holes = tick
        if tick == horizon:
            break
        if extra_rx:
            ready = min(extra_rx, MODEL["RING"] - queue.ready - queue.holes)
            rx_offered += extra_rx
            rx_admitted += ready
            arrivals.rx.extend([tick] * ready)
            queue.ready += ready
            queue.rx = bool(queue.ready)
        if extra_tx:
            arrivals.tx.extend([tick] * extra_tx)
            queue.reclaimable += extra_tx
            queue.tx = bool(queue.reclaimable)
        if not (extra_rx or extra_tx) and sample.completed and not port.timer:
            break

    assert (len(arrivals.tx), len(arrivals.rx), len(arrivals.holes)) == (
        queue.reclaimable, queue.ready, queue.holes)
    return dict(
        scope="poll-model", workload=name,
        variant="C3-hypothesis" if recover else mode.name,
        polls=tick, completion_requests=totals["completed"], collections=totals["collected"],
        alloc_attempts=totals["attempts"], rx_offered=rx_offered, rx_admitted=rx_admitted,
        tx_reclaimed=totals["tx"], rx_processed=totals["rx"],
        refill_published=totals["published"], peak_tx_rx=peak_rx_tx, peak_work=peak_work,
        max_service_wait_polls=arrivals.max_wait, oldest_pending_polls=arrivals.oldest(tick),
        pending_at_end=queue.reclaimable + queue.ready + queue.holes, holes_at_end=queue.holes,
        first_no_holes_poll=first_no_holes,
    )


def compare_model():
    cases = (
        # name, TX, RX, raw RX, TX/poll, RX/poll, temporary OOM polls, horizon
        (("mixed", 63, 40, False, 0, 0, 0, 16), 0),
        (("rx-full", 0, 128, False, 0, 0, 0, 16), 0),
        (("old-debt-rx", 0, 64, False, 0, 64, 0, 8), 64),
        (("repeated-oom", 65, 16, False, 0, 0, 3, 16), 48),
        (("raw-rx-under-tx", 65, 1, True, 64, 0, 0, 16), 0),
    )
    for case, debt in cases:
        rows = [modeled(case, MODEL[name], debt) for name in ("R4", "C1", "C2")]
        rows.append(modeled(case, MODEL["C2"], debt, recover=True))
        if case[0] == "old-debt-rx":
            assert rows[2]["holes_at_end"] == 64 and rows[3]["holes_at_end"] == 0
            assert rows[3]["first_no_holes_poll"] == 4
        if case[0] == "raw-rx-under-tx":
            assert all(row["rx_processed"] == 0 for row in rows)
        if case[0] in ("mixed", "rx-full", "repeated-oom"):
            assert all(row["pending_at_end"] == 0 for row in rows)
        yield from rows


def compare_driver(tree):
    rings = runpy.run_path(str(HERE / "c1/check.py"))
    fields = ("workload", "variant", "polls", "mmio_reads", "mmio_writes",
              "tx_queue_locks", "main_rearms", "alloc_attempts",
              "tx_reclaimed", "rx_processed", "refill_published", "peak_tx_rx", "peak_work",
              "first_rx_ack_poll")
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        with redirect_stdout(sys.stderr):
            rings["write_core"](tree, tmp)
            sources = rings["apply_c1"](tree, tmp)
        for candidate, source in enumerate(sources):
            binary = rings["compile_rings"](source, bool(candidate), tmp)
            result = subprocess.check_output([binary, "cost"], text=True, timeout=30)
            rows = list(csv.DictReader(result.splitlines(), fieldnames=fields))
            if len(rows) != 2 or any(None in row or None in row.values() for row in rows):
                raise ValueError("unexpected extracted-driver cost data")
            for row in rows:
                yield dict(scope="ring-source", **row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, help="stock r4 tree for the C ring fixture")
    args = parser.parse_args()
    model_rows = list(compare_model())
    driver_rows = list(compare_driver(args.tree)) if args.tree else []
    matched = {(row["workload"], row["variant"]): row for row in model_rows}
    for row in driver_rows:
        expected = matched[row["workload"], row["variant"]]
        for field in ("polls", "alloc_attempts", "tx_reclaimed", "rx_processed",
                      "refill_published", "peak_tx_rx", "peak_work"):
            if int(row[field]) != expected[field]:
                raise ValueError(f"{row['workload']} {row['variant']}: {field} differs from model")
    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(model_rows)
    writer.writerows(driver_rows)


if __name__ == "__main__":
    main()
