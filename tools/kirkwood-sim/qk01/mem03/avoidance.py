# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional work before costing. Linux 6.12.119, ordinary MD RAID5 reads."""
import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path

from mem03.kernel.verify import INPUTS
from mem03.model import simulate

SOURCE = "drivers/md/raid5.c"
RULE = "md-raid5-read-6.12.119-v1"


@dataclass(frozen=True)
class Conditions:
    # Applies independently to each chunk, after mapping to the target member.
    healthy: bool | None = None
    no_reshape: bool | None = None
    stripe_cached: bool | None = None  # r5c_big_stripe_cached, NOT page cache
    member_usable: bool | None = None  # including replacement / recovery_offset
    badblock: bool | None = None
    read_ok: bool | None = None         # member endio, not the top-level result
    biofill_seen: bool | None = None    # positive path witness, not a bypass counter

    def __post_init__(self):
        if any(v is not None and type(v) is not bool for v in asdict(self).values()):
            raise ValueError("use boolean or unknown")


def decision(c, inside):
    # A rejected fast path does not prove that biofill ran. Even a submitted
    # aligned read may be put on the retry list by raid5_align_endio.
    for key, value, wanted in (
        ("healthy", c.healthy, True), ("no_reshape", c.no_reshape, True),
        ("in_chunk_boundary", inside, True), ("stripe_cached", c.stripe_cached, False),
        ("member_usable", c.member_usable, True), ("badblock", c.badblock, False),
        ("read_ok", c.read_ok, True),
    ):
        if value is not wanted:
            reason = ("unknown:" if value is None else "failed:") + key
            if c.biofill_seen is True:
                return "executed", reason
            return "unknown", reason
    if c.biofill_seen is True:
        raise ValueError("biofill and successful direct member read on same segment")
    return "avoided", "direct_member_endio"


def read(request_id, sector, sectors, chunk, previous, conditions):
    """Split at current chunk boundaries. All sizes/offsets in 512 B sectors.

    conditions is an explicit vector, never an implicit healthy default.
    Segments outside the fast path are accounting ranges, not inferred bio IDs.
    """
    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError("missing request id")
    if (any(type(n) is not int for n in (sector, sectors, chunk, previous))
            or sector < 0 or sectors <= 0 or min(chunk, previous) <= 0
            or chunk & (chunk-1) or previous & (previous-1)):
        raise ValueError("invalid MD geometry")
    end = sector + sectors
    if len(conditions) != (end-1)//chunk - sector//chunk + 1:
        raise ValueError("one set of conditions per accounting range")
    limit = min(previous, chunk)
    rows = []
    for i, data in enumerate(conditions):
        c = Conditions(**data)
        length = min(end-sector, chunk-sector%chunk)
        inside = sector%limit + length <= limit
        state, reason = decision(c, inside)
        rows.append(dict(rule=RULE, source_sha256=INPUTS[SOURCE],
                         source_kind="model", fit_allowed=False,
                         request_id=request_id, segment=i, sector=sector,
                         bytes=512*length, chunk_sectors=chunk, previous_sectors=previous,
                         conditions=dict(**asdict(c), in_chunk_boundary=inside),
                         operation="ops_run_biofill", status=state, reason=reason))
        sector += length
    return rows


def replay(requests):
    seen = set()
    rows = []
    for request in requests:
        key = request["request_id"]
        if key in seen:
            raise ValueError("duplicate request")
        seen.add(key)
        rows.extend(read(**request))
    return rows


def summarize(rows):
    counts = {k: 0 for k in ("executed", "avoided", "unknown")}
    for row in rows:
        counts[row["status"]] += row["bytes"]
    return dict(range_B=counts, total_B=sum(counts.values()), fit_allowed=False)


def copy_cost(row, cpu_ns, path=None, *, eligible=None):
    """One explicitly eligible 4 KiB segment only. Never extrapolate savings."""
    if row["status"] == "avoided":
        return dict(cpu_work_ns=0, engine_ns=0)
    if row["status"] != "executed" or eligible is not True or row["bytes"] != 4096:
        return dict(cpu_work_ns=None, engine_ns=None)
    sample = simulate(cpu_ns, path, count=1, size=4096, vectors=2, load=0)
    return {k: sample[k] for k in ("cpu_work_ns", "engine_ns")}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("requests", type=Path)
    args = cli.parse_args()
    rows = replay(json.loads(args.requests.read_text(encoding="utf-8")))
    print(json.dumps(dict(rows=rows, summary=summarize(rows)), sort_keys=True, indent=2))
