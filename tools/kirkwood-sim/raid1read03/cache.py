# SPDX-License-Identifier: GPL-3.0-or-later
"""One NFSD worker. Sensitivity to shared client/server memory, not a fit."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from .policy import MIB

DEST = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/raid1-read-03/cache-v1"
PIN = "4f45ce09a674615fc955d10ea4e3c2f95d4ec1d14407da3731e5d5fac3886372"


def extract(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("unexpected guest edition")
    arms = {}
    for run, data in json.loads(raw)["runs"].items():
        for name, row in zip(("keep", "release8"), data["doses"], strict=True):
            if (row["mode"], row["md_kib"], row["kib"], row["step_kib"]) != (3, 128, 270336, 128):
                raise ValueError("guest geometry")
            arms[run+"-"+name] = dict(
                memtotal_kib=int(data["vmstat"][0].split()[1]), seal=data["seal"]["console"],
                client_reads=row["client_reads"], cache=row["cache"],
                grants=row["checkpoints_kib_grants"],
                final={k: row["final"][k] for k in ("first", "last", "maxgap", "breaks")})
    return dict(cache_public_sha256=PIN, arms=arms)


def budget(free_pages, reserve_mib):
    """First 8 MiB boundary where requested footprint exceeds an imposed budget."""
    capacity = free_pages/MIB - reserve_mib
    return {name: next((d for d in range(8, 265, 8)
                         if d + min(d, client_cap) > capacity), None)
            for name, client_cap in (("keep", 264), ("release8", 8), ("separate", 0))}


def reduce_arm(row):
    cache = row["cache"]
    if [r[0] for r in cache] != list(range(0, 270337, 8192)):
        raise ValueError("cache coverage")
    k = next(i for i, r in enumerate(cache) if r[1:3] != cache[0][1:3])
    pts = row["grants"]
    # First departure from a full GROW512 streak, not first missed BIO.
    missed = next(i for i, (kib, n) in enumerate(pts) if n < kib//512 - 32)
    return dict(first_pgscan_mib=[8*(k-1), 8*k],
                inactive_growth_per_page_at64=round((cache[8][4]-cache[0][4])/(64*MIB), 4),
                first_deficit_mib=[pts[j][0]//1024 for j in (missed-1, missed)],
                grants_at117=dict(pts)[117*1024], grants_final=pts[-1][1],
                grants_after_deficit=pts[-1][1]-pts[missed][1],
                final_marker_to_end_pages=(1024+264)*MIB-row["final"]["last"],
                maxgap_between_markers_pages=row["final"]["maxgap"],
                budget_crossing_mib_by_reserve={str(r): budget(cache[0][3], r)
                                                for r in (0, 8, 16)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guest", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    inputs = extract(args.guest.read_bytes()) if args.guest else json.loads((DEST/"arms.json").read_bytes())
    summary = {k: reduce_arm(v) for k, v in inputs["arms"].items()}
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    for name, data in (("arms", inputs), ("sensitivity", summary)):
        path = (args.out or DEST)/(name+".json")
        raw = (json.dumps(data, sort_keys=True, indent=2)+"\n").encode()
        if args.out:
            path.write_bytes(raw)
        elif path.read_bytes() != raw:
            raise SystemExit(f"mismatch {name}")
        print(name, sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
