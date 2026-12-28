"""Public SIM-08 v2 replay. Optionally recompute from the lab's two sets of traces."""

import argparse
import json
from pathlib import Path

from ..__main__ import PUBLIC as V1
from ..__main__ import dump, matrix
from ..measure import check, digest
from . import barrier, carry, deadline, drbd, observed, pacing, resumes, sectors
from .pressure import reduce as pressure

HERE = Path(__file__).resolve().parent
PUBLIC = V1.parent / "v2"


def read(name):
    return json.loads((PUBLIC / (name + ".json")).read_text())


def verify():
    manifest = read("manifest")
    for section, base in [
        ("modules", HERE),
        ("dependencies", HERE.parent.parent),
        ("sources", PUBLIC.parents[1]),
        ("attachments", PUBLIC),
    ]:
        for name, sha in manifest[section].items():
            check(digest(base / name) == sha)
    check(
        (PUBLIC / "SHA256SUMS.txt").read_text()
        == "".join(f"{digest(p)}  {p.name}\n" for p in sorted(PUBLIC.glob("*.json")))
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--generate", type=Path)
    args = parser.parse_args()
    if args.generate:
        if not args.archive:
            parser.error("need archive")
        args.generate.mkdir()
    else:
        verify()
    extra = args.archive / "addendum" if args.archive else None
    old = resumes.extract(args.archive) if extra else read("resumes")
    raw = observed.extract(extra) if extra else read("sessions")
    geometry = matrix(extra) if extra else read("matrix")
    other = matrix(extra / "deadline") if extra else read("matrix-deadline")
    third = matrix(extra / "sectors") if extra else read("matrix-sectors")
    fourth = matrix(extra / "carry") if extra else read("matrix-carry")
    fifth = matrix(extra / "pressure") if extra else read("matrix-pressure")
    sixth = matrix(extra / "classes") if extra else read("matrix-classes")
    cpu = pressure.extract(extra / "pressure") if extra else read("cpu")
    controls = matrix(None)
    check(len(raw) == 20 and set(raw) == {"-".join(z) for z in observed.ZONES})
    for a, b in zip(
        geometry + other + third + fourth + fifth + sixth, controls * 6, strict=True
    ):
        check(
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
    for name, value in [
        ("resumes", old),
        ("returns", resumes.report(old)),
        ("matrix", geometry),
        ("matrix-deadline", other),
        ("matrix-sectors", third),
        ("matrix-carry", fourth),
        ("matrix-pressure", fifth),
        ("matrix-classes", sixth),
        ("cpu", cpu),
        ("pressure", pressure.report(cpu)),
        ("carry", carry.report()),
        ("drbd", drbd.report()),
        ("sectors", sectors.report()),
        ("barrier", barrier.report()),
        ("pacing", pacing.report()),
        ("deadline", deadline.report()),
        ("sessions", raw),
        ("scores", observed.report(raw)),
    ]:
        if name in ("sessions", "scores", "cpu", "pressure"):
            value = json.loads(dump(value))
        text = dump(value)
        if args.generate:
            (args.generate / (name + ".json")).write_text(text)
        else:
            check((PUBLIC / (name + ".json")).read_text() == text)
        print("SIM-08 v2", name, "OK")


if __name__ == "__main__":
    main()
