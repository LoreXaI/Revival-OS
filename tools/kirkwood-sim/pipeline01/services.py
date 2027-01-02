# SPDX-License-Identifier: GPL-3.0-or-later
"""Endpoint phase analysis, immutable READ-01B deliveries. No sockets or targets."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

PIN = "16e310cf0a85d82a2bb3c09a334f5687886b958e435ca63950e2f4367c6ad4ce"
MIB = 1 << 20


def phase(delivery_ns):
    """Classify 1 MiB gaps by offset, without assigning wire or disk events."""
    if len(delivery_ns) != 264:
        raise ValueError("whole 264 MiB required")
    gap = [b-a for a, b in zip([0]+delivery_ns, delivery_ns)]
    if min(gap) <= 0:
        raise ValueError("unordered delivery")

    def describe(ns):
        return dict(n=len(ns), min_ms=round(min(ns)/1e6, 3),
                    median_ms=round(median(ns)/1e6, 3),
                    max_ms=round(max(ns)/1e6, 3),
                    elapsed_pct=round(100*sum(ns)/sum(gap), 3))

    # From the 1st to the 8th MiB of each aligned 8 MiB: on a single
    # 1 Gbit/s link with no compression, at most elapsed_ns / 8 new bytes
    # could arrive. The balance had crossed the link by the first mark.
    ahead = [max(0., 7 - (delivery_ns[i+7]-delivery_ns[i])/(8*MIB))
             for i in range(0, len(delivery_ns), 8)]
    return dict(first_in_16=describe(gap[::16]), ninth_in_16=describe(gap[8::16]),
                other=describe([t for i,t in enumerate(gap) if i % 8]),
                marks_at_least_350ms=[i for i,t in enumerate(gap, 1) if t >= 350_000_000],
                min_already_received_mib_at_first_mark_of_each_8=int(min(ahead)*1000)/1000)


def replay(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("expected GROW512 nfs-read-01b-v1/data.json")
    rows = json.loads(data)
    return {r['test']:phase(r['delivery_ns']) for r in rows if r['verified']
            and r['test'].startswith(('smb-final/', 'http/', 'http-followup/'))
            and len(r['delivery_ns'])==264}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    print(json.dumps(replay(parser.parse_args().data), sort_keys=True, indent=2))
