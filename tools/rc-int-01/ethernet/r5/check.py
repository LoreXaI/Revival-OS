#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test the exact H3 source in a prepared r5 Linux tree with pinned host shims."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from apply import read_series


def materialize(directory, commit, prefix, names):
    directory.mkdir(parents=True)
    for name in names:
        (directory / name).write_bytes(subprocess.check_output(
            ["git", "-C", HERE, "show", f"{commit}:{prefix}/{name}"]))


def run(tree, tmp):
    series = read_series()
    driver = (tree / series["driver"]).read_bytes()
    if hashlib.sha256(driver).hexdigest() != series["profiles"]["H3"]["sha256"]:
        raise ValueError("expected exact H3 source")
    guards = tmp / "guards"
    materialize(guards, series["source"], "tools/ethernet-consolidation/guards",
                ("check.py", "split.py", "cases.c", "inject.h", "host.json"))
    materialize(tmp / "mem/driver", series["mem"], "tools/kirkwood-sim/mem01/driver",
                ("host.c", "shim.h"))
    sys.path.insert(0, str(guards))
    check = runpy.run_path(str(guards / "check.py"))["check"]
    original = check(driver.decode(), 3, tmp, tmp / "mem")
    if original != json.loads((guards / "host.json").read_bytes())["H3"]:
        raise ValueError("changed historical guard result")
    cases = guards / "cases.c"
    prefix, sep, _ = cases.read_text().partition("int main(void)")
    if not sep:
        raise ValueError("fixture entry point")
    cases.write_text(prefix + (HERE / "retry.c").read_text())
    extra = check(driver.decode(), 3, tmp, tmp / "mem")
    # The historical wrapper reports a fixed MTU series, only run by the original.
    extra.pop("mtu_reopens")
    return {"guard_replay": original, "retry": extra, "scope": "host-only", "fit_allowed": False}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree", type=Path)
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(run(cli.parse_args().tree, Path(work)), indent=2, sort_keys=True))
