"""Descriptive decomposition of the locked grid. No fitting or policy selection."""
import csv
import json
from hashlib import sha256
from pathlib import Path
import sys

from ..scan import BASE, GRID, ORIGINAL, valid, gain, best


def analyse(folder):
    expected = json.loads((Path(__file__).parents[1] / "results/manifest.json").read_bytes())
    for split in ("train", "validation", "test"):
        source = folder / (split + ".jsonl")
        raw = source.read_bytes()
        if sha256(raw).hexdigest() != expected["results"][source.name]:
            raise ValueError(f"{split} digest mismatch")
        for line in raw.splitlines():
            case = json.loads(line)
            rows = case["arms"]
            if len(rows) != len(GRID) or not valid(rows[ORIGINAL]):
                raise ValueError("incomplete or invalid reference")
            reference = rows[ORIGINAL]
            winner = best(case)
            row = dict(split=split, case=case["case"]["name"],
                       eligible=sum(map(valid, rows)), ties=sum(
                           valid(r) and r["cpu_ns"] == rows[winner]["cpu_ns"] for r in rows),
                       optimum="/".join(map(str, GRID[winner])),
                       all_pct=gain(reference, rows[winner]))
            for axis, name in enumerate(("tx", "rx", "refill")):
                subset = [r for p, r in zip(GRID, rows) if valid(r) and all(
                    p[j] == BASE[j] for j in range(3) if j != axis)]
                row[name+"_only_pct"] = max(gain(reference, r) for r in subset)
            yield row


if __name__ == "__main__":
    data = list(analyse(Path(sys.argv[1])))
    out = csv.DictWriter(sys.stdout, fieldnames=data[0].keys(), delimiter="\t", lineterminator="\n")
    out.writeheader()
    out.writerows(data)
