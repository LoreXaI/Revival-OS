# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04 evidence replay only. Never boot guests or contact a service."""

import argparse
import json
from pathlib import Path

from . import (
    admission,
    boundary,
    budget,
    flight,
    kernel,
    layout,
    legacy,
    memory,
    plain,
    rings,
    service,
    smb,
    storage,
    transport,
)
from .transfer import HERE, check, digest

EVIDENCE = HERE.parents[2] / "wiki/docs/testing/evidence"
DATA = EVIDENCE / "mem04/v1"


def read(name):
    return json.loads((DATA / (name + ".json")).read_bytes())


def canonical(data):
    return json.loads(json.dumps(data, allow_nan=False))


def verify():
    m = read("manifest")
    files = m["attachments"] | {"manifest.json": digest(DATA / "manifest.json")}
    for root, items in ((DATA, files), (HERE, m["modules"]), (EVIDENCE, m["sources"])):
        for path, h in items.items():
            check(digest(root / path) == h, path)
    check(
        (DATA / "SHA256SUMS.txt").read_text()
        == "".join(f"{h}  {p}\n" for p, h in sorted(files.items())),
        "inventory",
    )


def history():
    data = read("legacy")
    audit = legacy.public(legacy.sources())
    check(all(data[k] == v for k, v in canonical(audit).items()), "legacy git")
    return {
        "files": data["files"],
        "m1": data["m1"]["cells"],
        "hybrid": data["hybrid"]["cells"],
        "thresholds": audit["returns"],
        "physical": audit["historical"],
    }


def report():
    return canonical(
        {
            "schema": "mem04-v1",
            "fit_allowed": False,
            "historical": history(),
            "memory": memory.report(read("memory")),
            "transport": transport.report(read("transport")),
            "extra": boundary.report(read("extra")),
            "budget": budget.report(read("budget")),
            "kernel": kernel.report(read("kernel")),
            "smb": smb.report(read("smb")),
            "storage": storage.report(read("storage")),
            "f6_g13": rings.report(),
            "service": service.report(),
            "plain": plain.report(read("plain")),
            "layout": layout.report(read("layout")),
            "flight": flight.report(read("flight")),
            "admission": admission.report(read("admission")),
        }
    )


def compare_archive(archive):
    root = archive / "mem-04"
    obj = read("layout")
    layout.report(obj)
    for name, key in [
        ("control.o", "control"),
        ("layout.o", "object"),
        ("layout.bin", "binary"),
    ]:
        check(digest(root / "layout" / name) == obj[key], name)
    for name, value in (
        ("legacy", legacy.report(archive / "kirkwood-sim/mem01-emFBKLfI")),
        ("memory", memory.extract(archive)),
        ("storage", storage.extract(root / "storage")),
        ("kernel", kernel.extract(root / "kernel/diagnostic")),
        ("smb", smb.extract(root / "smb")),
        ("transport", transport.extract(root)),
        ("budget", budget.extract(root)),
        ("plain", plain.extract(root / "plain")),
        ("flight", flight.extract(root)),
        ("extra", boundary.extract(root)),
        ("admission", admission.extract(root)),
    ):
        check(canonical(value) == read(name), name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.archive or args.verify:
        verify()
        if args.archive:
            compare_archive(args.archive)
        check(report() == read("report"), "report")
        print("MEM-04 PASS", "archive" if args.archive else "public")
    else:
        print(
            json.dumps(report(), sort_keys=True, separators=(",", ":"), allow_nan=False)
        )


if __name__ == "__main__":
    main()
