#!/usr/bin/env python3
"""Replay the private p1/module/boot compatibility checks, including negative cases."""
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

from check import inspect


def verify(kernel, roots, expected):
    pairs = [("R0","S0"), ("ETH-H","S0"), ("R1","S0"), ("X0","X0"), ("X1","X1")]
    if "S1" in expected:
        pairs += [(driver, "S1") for driver in ("R0","ETH-H","R1")]
    passed = [inspect(kernel, roots, profile, label, expected[label]) for profile,label in pairs]
    rejected = []
    for profile,label in [("X0","X1"),("X1","X0"),("X1","S0"),("R0","X0")]:
        try:
            inspect(kernel, roots, profile, label, expected[label])
        except ValueError as exc:
            if str(exc) != "p1 kernel/modules mismatch":
                raise
            rejected.append(dict(profile=profile, root=label, reason=str(exc)))
        else:
            raise ValueError("unexpected mixed pair acceptance")
    return dict(passed=passed, rejected=rejected, boot="static only", physical=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kernel",type=Path)
    cli.add_argument("roots",type=Path)
    for role in ("S0","X0","X1","S1"):
        cli.add_argument("--"+role, required=role!="S1")
    args = cli.parse_args()
    pins = {k:v for k,v in vars(args).items() if k in ("S0","S1","X0","X1") and v}
    with redirect_stdout(sys.stderr):
        result = verify(args.kernel,args.roots,pins)
    print(json.dumps(result, indent=2, sort_keys=True))
