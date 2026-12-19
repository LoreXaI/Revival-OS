"""Verify an isolated SATA checkout and reproduce every generated public table."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def verify(tree):
    env = os.environ.copy()
    env.pop("TREE_R4", None)
    if tree:
        env.update(TREE_R4=str(tree.resolve()), ASAN_OPTIONS="detect_leaks=0")
    py = [sys.executable, "-B"]
    subprocess.run([*py, "-m", "unittest", "discover"], cwd=HERE, env=env, check=True, timeout=120)
    for script, args, expected in (("progress.py", [], "progress.json"),
                                   ("sensitivity.py", [], "sensitivity.tsv"),
                                   ("campaign.py", [], "results.tsv"),
                                   ("compare.py", ["results.tsv"], "comparisons.tsv")):
        data = subprocess.check_output([*py, script, *args], cwd=HERE, env=env, timeout=300)
        if data != (HERE / expected).read_bytes():
            raise ValueError(f"{expected} differs")
        print(expected, "OK", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, help="optional Linux r4 sources for native tests")
    verify(parser.parse_args().tree)
