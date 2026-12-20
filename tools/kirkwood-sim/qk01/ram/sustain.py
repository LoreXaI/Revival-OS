# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed long confirmation separate from the 32 MiB screening series."""
import argparse
import json
from pathlib import Path
if __package__:
    from . import study
else:
    import study


def plan():
    return dict(schema="qk-ram-sustain-v1", steps=[
        dict(id=f"s{r+1}-{i+1:02}", operation=study.OPS[(i+r) % 3],
             size_KiB=8192, total_MiB=512, seed=1001 + 100*r + i)
        for r in range(3) for i in range(3)])


def reduce(rows):
    return study.reduce(rows, campaign=plan())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rows", type=Path, nargs="?")
    args = cli.parse_args()
    result = plan() if args.rows is None else reduce([
        json.loads(line, object_pairs_hook=study.unique) for line in args.rows.read_text().splitlines()])
    print(json.dumps(result, indent=2, allow_nan=False))
