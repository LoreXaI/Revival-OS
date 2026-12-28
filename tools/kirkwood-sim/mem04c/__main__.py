# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only public replay. Both private archive roots are optional."""

import argparse
from pathlib import Path

from . import (
    DATA,
    HERE,
    PHY,
    arm,
    bench,
    check,
    contrast,
    dump,
    geometry,
    page,
    physical,
    read,
    sata,
    services,
    sha,
)


def reports(path=DATA):
    profile = physical.report(read(path / "counters.json"))
    original = arm.report(read(path / "guest.json"))
    shifted = arm.report(read(path / "shifted.json"))
    geo = geometry.report()
    changes = contrast.report(
        original, read(path / "control.json"), shifted, geo, profile
    )
    return dict(
        profile=profile,
        arm=original,
        repeat=shifted,
        geometry=geo,
        sata=sata.report(),
        services=services.report(),
        contrast=changes,
        comparison=dict(
            ticks=bench.ticks(read(path / "guest.json"), read(path / "shifted.json")),
            **{
                name: bench.summarize(group["raw"])
                for name, group in read(path / "micro.json").items()
            },
        ),
    )


def inputs(path):
    yield "micro", bench.archive(path)
    for i, name in enumerate(("guest", "control", "shifted"), 1):
        yield name, arm.archive(path / f"arm{i}", i)


def verify(archive=None, phy=None):
    m = read(DATA / "manifest.json")
    for base, key in ((DATA, "attachments"), (HERE, "code"), (PHY, "phy01")):
        for name, h in m[key].items():
            check(sha(base / name) == h, name)
    check(
        (DATA / "SHA256SUMS.txt").read_text()
        == "".join(f"{sha(p)}  {p.name}\n" for p in sorted(DATA.glob("*.json"))),
        "inventory",
    )
    page.verify(read(DATA / "page.json"))
    if phy is not None:
        check(
            physical.archive(phy) == read(DATA / "counters.json"), "physical counters"
        )
    if archive is not None:
        for name, data in inputs(archive):
            check(data == read(DATA / (name + ".json")), name)
    for name, value in reports().items():
        check(dump(value) == (DATA / (name + ".json")).read_text(), name)
    print(
        "MEM-04C PASS",
        "guest raw" if archive else "guest extract",
        "PHY raw" if phy else "PHY extract",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--phy", type=Path)
    args = parser.parse_args()
    verify(args.archive, args.phy)
