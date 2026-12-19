#!/usr/bin/env python3
"""Compare separate C3 refill recovery against the compiled C2 extracts."""

import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
C2 = runpy.run_path(str(HERE.parent / "c2/check.py"))
PATCH = C2["PATCH"].with_name("c3-mv643xx-refill-debt-turn.patch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="stock r4 Linux 6.12.119 source tree")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        C2["write_core"](args.tree, tmp)
        _, _, c2 = C2["apply_c2"](args.tree, tmp)
        subprocess.run(["patch", "--fuzz=0", "--batch", "--forward", "-p1", "-i", PATCH],
                       cwd=tmp, check=True)
        c3 = C2["BASE"]["checked"](
            (tmp / C2["DRIVER"]).read_text(),
            "2e93e4b77d3f3b4edcf6119ed4cb7398e411f486b90d35ad2707f4e1a73bf61b", "C3",
        )
        if C2["BASE"]["run_orion"](c2, tmp) != C2["BASE"]["run_orion"](c3, tmp):
            raise ValueError("C3 changed an Orion scenario")
        print("C2 and C3: 1750 identical Orion rows", flush=True)
        for enabled, source in enumerate((c2, c3)):
            C2["prepare_headers"](source, tmp)
            binary = tmp / f"recover-{enabled}"
            subprocess.run([*C2["CC"], "-I", tmp, "-I", HERE.parent / "c2",
                            f"-DC3={enabled}", HERE / "recover.c", "-o", binary], check=True)
            subprocess.run([binary], check=True, timeout=30)


if __name__ == "__main__":
    main()
