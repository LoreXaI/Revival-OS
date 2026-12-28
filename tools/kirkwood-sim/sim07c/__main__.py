# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic public replay, never runs QEMU or accesses lab equipment."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import (
    bridge,
    credit,
    delivery,
    feedback,
    geometry,
    history,
    path,
    physical,
    progress,
    receiver,
)

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parents[2] / "wiki/docs/testing/evidence"
DATA = EVIDENCE / "sim07c/v1"


def read(name):
    return json.loads((DATA / name).read_bytes())


def verify_files():
    m = read("manifest.json")
    hashes = m["attachments"] | {
        "manifest.json": sha256((DATA / "manifest.json").read_bytes()).hexdigest()
    }
    for root, files in ((DATA, hashes), (EVIDENCE, m["sources"]), (HERE, m["modules"])):
        for name, pin in files.items():
            bridge.check(sha256((root / name).read_bytes()).hexdigest() == pin, name)
    inventory = "".join(f"{h}  {name}\n" for name, h in sorted(hashes.items()))
    bridge.check(inventory == (DATA / "SHA256SUMS.txt").read_text(), "inventory")


def report():
    trials = read("bridge.json")
    return {
        "schema": "sim07c-v1",
        "fit_allowed": False,
        "guest": {k: bridge.report(v) for k, v in trials.items()},
        "delivery": delivery.report(read("delivery.json")),
        "credit": credit.report(read("credit.json")),
        "credit5": credit.report5(read("credit5.json")),
        "physical": physical.report(read("windows.json")),
        "progress": progress.report(),
        "path": path.report(),
        "history": history.report(read("mac.json")),
        "geometry": geometry.report(),
        "receiver": receiver.report(),
        "feedback": feedback.report(),
    }


def compare_archive(archive):
    """Read only fixed sealed inputs, never boot guests."""
    base = archive / "eth-06/b"
    series = archive / "sim-07c"
    trials = {
        key: bridge.extract(series / folder / "guest.jsonl")
        for key, folder in (("G", "guest-kmuD"), ("G3", "g3-90e7"))
    }
    for name, value in [
        ("bridge", trials),
        ("mac", history.extract(base / "vendor85")),
        ("windows", physical.extract(base)),
        ("delivery", delivery.extract(series / "delivery-g2")),
        ("credit", credit.extract(series / "credit-g4")),
        ("credit5", credit.extract(series / "credit-g5", credit.ORDER5)),
    ]:
        bridge.check(value == read(name + ".json"), name)
    print("OK SIM-07C, 6 archived witnesses")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument(
        "--archive",
        type=Path,
        help="also compare closed private inputs (needs PYTHONPATH=qk01)",
    )
    args = parser.parse_args()
    if args.archive:
        args.verify = True
        compare_archive(args.archive)
    if args.verify:
        verify_files()
    payload = json.dumps(report(), sort_keys=True, allow_nan=False, indent=2) + "\n"
    if args.verify:
        bridge.check((DATA / "report.json").read_text() == payload, "replay mismatch")
        print("OK SIM-07C v1", sha256(payload.encode()).hexdigest())
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
