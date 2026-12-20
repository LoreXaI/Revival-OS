#!/usr/bin/env python3
"""RC-INT-01 v2. Transform one known 6.12.119 driver in an isolated kernel tree."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PIN = "d7710117c3fd619d6ca64cba504cdf5c7c5c10508ac1d046fc0a765d00ce9a79"
ORDER = ("r4-firmware", "C1", "R0", "H1", "H2", "H3", "ETH-H", "R1")
TARGETS = {"stock": ORDER[0], "R0":"R0", "H3":"H3", "ETH-H":"ETH-H", "R1":"R1"}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def digest(blob):
    return sha256(blob).hexdigest()


def read_series():
    raw = (HERE / "series.json").read_bytes()
    need(digest(raw) == PIN, "series manifest drift")
    series = json.loads(raw)
    for name in ORDER[1:]:
        item = series["profiles"][name]
        patch = (HERE / item["file"]).read_bytes()
        need(digest(patch) == item["file_sha256"], "patch drift "+name)
    return series


def transform(data, wanted, require=None):
    series = read_series()
    profiles = series["profiles"]
    old = next((name for name in ORDER if profiles[name]["sha256"] == digest(data)), None)
    need(old in TARGETS.values(), "unknown or intermediate driver")
    if require:
        need(old == TARGETS[require], "mismatched starting profile")
    current = ORDER.index(old)
    end = ORDER.index(TARGETS[wanted])
    direction = -1 if end < current else 1
    actions = []
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / series["driver"]
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
        while current != end:
            next_index = current + direction
            row = profiles[ORDER[max(current, next_index)]]
            delta = (HERE / row["file"]).read_bytes()
            need(digest(delta) == row["file_sha256"], "patch drift")
            log = subprocess.check_output(
                ["patch", "-p1", "--batch", "--fuzz=0", "-R" if direction < 0 else "--forward"],
                cwd=work, input=delta, env=dict(os.environ, LC_ALL="C"))
            need(log == ("patching file "+series["driver"]+"\n").encode(), "not an exact match")
            after = digest(path.read_bytes())
            need(after == profiles[ORDER[next_index]]["sha256"], "stage mismatch")
            actions.append(dict(file=row["file"], sha256=row["file_sha256"],
                                reverse=direction < 0, result_sha256=after))
            current = next_index
        result = path.read_bytes()
    return result, dict(series_sha256=PIN, source=series["source"], base=series["base"],
                        before=old, requested=wanted, actions=actions,
                        input_sha256=digest(data), driver_sha256=digest(result))


def install(src, wanted, require):
    path = src.resolve(strict=True) / read_series()["driver"]
    need(path.resolve(strict=True) == path and path.is_file(), "not a regular driver")
    before = path.read_bytes()
    result, report = transform(before, wanted, require)
    if before != result:
        with tempfile.TemporaryDirectory(dir=path.parent) as work:
            pending = Path(work) / path.name
            pending.write_bytes(result)
            pending.chmod(stat.S_IMODE(path.stat().st_mode))
            need(path.read_bytes() == before, "source changed during preparation")
            pending.replace(path)  # Detach hardlinked mirrors. Never write into a sibling build.
    need(path.read_bytes() == result, "installation failed")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("src", type=Path)
    cli.add_argument("profile", choices=TARGETS)
    cli.add_argument("--require", choices=TARGETS, help="refuse any other input profile")
    args = cli.parse_args()
    print(json.dumps(install(args.src, args.profile, args.require), indent=2))
