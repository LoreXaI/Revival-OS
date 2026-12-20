# SPDX-License-Identifier: GPL-3.0-or-later
"""120 KiB only. Reverse order for the second seed in each experiment."""
import argparse
import json

WORDS = (0, 4, 8, 16, 32)
PAIRS = tuple((s, WORDS[(i+d)%5]) for d in range(5) for i,s in enumerate(WORDS))
LAYOUT = tuple((s,d) for s in (24,25) for d in (0,16,24))


def sequence(name, pairs):
    return dict(schema=f"mem-02-{name}-v1", steps=[
        dict(id=f"{name[0]}{r}-{k:02d}",argv=["copy","122880",str(s),str(d),str(r)])
        for r,seq in enumerate((pairs, pairs[::-1]),1)
        for k,(s,d) in enumerate(seq,1)])


def plan():
    return sequence("words", PAIRS)


def layout_plan():
    return sequence("layout", LAYOUT)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--layout", action="store_true")
    print(json.dumps(layout_plan() if cli.parse_args().layout else plan(), indent=2))
