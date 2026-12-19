"""Publish both competing HC ACK hypotheses, including every stranded request."""
import csv
from itertools import product
import sys

from campaign import PROFILES
from edma import check
from progress import race


def records():
    for kind, profile, phase, same, lag, blocked, preserve in product(
            ("pcie", "soc"), PROFILES, ("main", "ack", "index"), (False, True),
            (0, 1, 4, 9), (False, True), (True, False)):
        expected = not preserve and not same and phase == "main" and profile != "A" and lag < 4
        result = race(kind, profile, phase, same, lag, blocked, preserve, allow_pending=True)
        verdict = "ok" if result.quiet() else "pending"
        check(expected == (verdict == "pending"), "unexpected ACK sensitivity")
        yield dict(route=kind, profile=profile, phase=phase, same_port=int(same),
                   lag_us=lag, mask_300us=int(blocked), keep_new_count=int(preserve),
                   issued=result.issued, retired=len(result.retired), live_tags=sum(
                       len(port.tags) for port in result.ports), main=hex(result.main),
                   hc=hex(result.hc), actions=result.irq_locks, verdict=verdict)


if __name__ == "__main__":
    data = list(records())
    writer = csv.DictWriter(sys.stdout, fieldnames=data[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(data)
