"""Public SIM-08 replay or regeneration from a private archive."""

import argparse
import csv
import json
from pathlib import Path

from . import governor, measure, score, workloads

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parents[2] / "wiki/docs/testing/evidence/sim08/v1"


def dump(value):
    return (
        json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    )


def matrix(archive):
    if archive:
        root = archive / "matrix"
        rows = list(
            csv.DictReader(
                (root / "summary.tsv").read_text().splitlines(), delimiter="\t"
            )
        )
        for row in rows:
            measure.check(
                measure.digest(root / (row["case"] + ".log")) == row["log_sha256"]
            )
    else:
        rows = json.loads((PUBLIC / "matrix.json").read_text())
    reference = (
        HERE.parents[2]
        / "docs/evidence/v1.91-rc1/storage-concurrency-data/arm926-6.12.119.tsv"
    )
    old = list(csv.DictReader(reference.read_text().splitlines(), delimiter="\t"))
    measure.check(len(rows) == len(old) == 12)
    for a, b in zip(rows, old):
        measure.check(
            all(
                a[k] == b[k]
                for k in (
                    "case",
                    "metadata",
                    "disks",
                    "checks",
                    "sha256_ok",
                    "e2fsck_ok",
                    "reassembly_ro",
                    "schedulers_mq_deadline",
                )
            )
        )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive", type=Path, help="SIM-08 raw sessions, including S5"
    )
    parser.add_argument(
        "--generate", type=Path, help="new directory, requires --archive"
    )
    args = parser.parse_args()
    if args.generate and not args.archive:
        parser.error("generation requires the private archive")
    if args.generate:
        args.generate.mkdir()
    else:
        for line in (PUBLIC / "SHA256SUMS.txt").read_text().splitlines():
            sha, name = line.split()
            measure.check(measure.digest(PUBLIC / name) == sha)
        manifest = json.loads((PUBLIC / "manifest.json").read_text())
        for name, sha in manifest["modules"].items():
            measure.check(measure.digest(HERE / name) == sha)
        for name, sha in manifest["sources"].items():
            measure.check(measure.digest(PUBLIC.parents[1] / name) == sha)
        for name, sha in manifest["dependencies"].items():
            measure.check(measure.digest(HERE.parent / name) == sha)
    guest = (
        measure.extract(args.archive)
        if args.archive
        else json.loads((PUBLIC / "guest.json").read_text())
    )
    for name, value in [
        ("matrix", matrix(args.archive)),
        ("guest", guest),
        ("score", score.report(guest)),
        ("governor", governor.report()),
        ("services", workloads.report()),
    ]:
        filename = name + ".json"
        if args.generate:
            (args.generate / filename).write_text(dump(value))
        else:
            measure.check((PUBLIC / filename).read_text() == dump(value))
        print("SIM-08", name, "OK")


if __name__ == "__main__":
    main()
