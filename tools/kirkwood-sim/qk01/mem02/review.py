# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the two standalone TX comparisons and gross historical copy mix."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from mem02 import cost, netreport, observed
from ram.study import check, unique

GRIDS = {"alignment": "copy", "word-grid": "words", "layout-grid": "layout",
         "lines": "lines", "prologue": "prologue", "observed": "observed"}


def review(folder):
    def read(name):
        return json.loads((folder / name).read_bytes(), object_pairs_hook=unique)

    manifest = read("manifest.json")
    check(manifest["fit_allowed"] is False and manifest["profile_update"] is False
          and manifest["topic"] == "qk01" and manifest["version"] == "mem-v1", "scope")
    names = {n + ".json" for n in [*GRIDS, "geometry", "net", "net24"]}
    check(set(manifest["attachments"]) == names, "incomplete lot")
    for name in names:
        check(sha256((folder / name).read_bytes()).hexdigest() ==
              manifest["attachments"][name], "digest " + name)
    tables, counts = {}, {}
    for key, schema in GRIDS.items():
        data = read(key + ".json")
        check(data["schema"] == f"mem02-{schema}-v1", key)
        tables[key] = cost.CopyTable(data)
        counts[key] = len(data["samples"])
    geometry = read("geometry.json")
    result = dict(counts=counts, mix=observed.mix(geometry, tables["observed"]))
    for label, phase in (("net", 48), ("net24", 24)):
        data = read(label + ".json")
        check(data["offsets"] == [r["payload_mod64"] for r in geometry], "payload")
        check(data["schema"] == ("mem02-net-v1" if phase == 48 else
                                 "mem02-net-dst24-v1"), "lot")
        summary = netreport.report(data)
        full = data["rows"][summary["preliminary"]:]
        check(all(r["blocks_mod64"] == (0 if r["variant"] == "align32" else phase)
                  for r in full), "workspace phase")
        result[label] = summary
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(json.dumps(review(cli.parse_args().folder), indent=2, allow_nan=False))
