# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the marker, memory and development-only classifier screens."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from raid1read03.__main__ import EVIDENCE, source
from raid1read03.cache import DEST
from . import continuity, markers, memory

OUT = EVIDENCE / "raid1-read-03b/v1"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--physical", type=Path, help="published raid1-read-phy evidence root")
    parser.add_argument("--out", type=Path, help="new directory, default verify published bytes")
    args = parser.parse_args()
    edges = memory.extract(args.physical) if args.physical else json.loads((OUT/"edges.json").read_bytes())
    if edges["pins"] != memory.PINS:
        raise ValueError("wrong physical edition")
    cache = source(DEST/"arms.json", continuity.PIN)
    vm = dict(history=memory.extrema(edges), scenarios=memory.geometry(),
              guest=memory.vm_sensitivity(cache))
    files = dict(edges=edges, memory=vm, continuity=continuity.evaluate(), markers=markers.evaluate())
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    for name, result in files.items():
        raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
        dst = (args.out or OUT)/(name+".json")
        if args.out:
            dst.write_bytes(raw)
        elif dst.read_bytes() != raw:
            raise SystemExit(f"mismatch {name}")
        print(name, sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
