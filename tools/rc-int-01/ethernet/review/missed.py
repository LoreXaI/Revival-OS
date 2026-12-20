"""Compare the C2 IRQ rearm decision using the historical, local host fixture."""
import argparse
from pathlib import Path
import runpy
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
LAB = "docs/evidence/v1.91-rc1/tools/ethernet"


def replace_once(path, before, after):
    text = path.read_text()
    if text.count(before) != 1:
        raise ValueError(f"unexpected fixture in {path.name}")
    path.write_text(text.replace(before, after))


def compare(tree, repo, tmp):
    app = runpy.run_path(str(HERE.parent / "apply.py"))
    series = app["read_series"]()
    root = tmp / LAB
    for name in ("c1/check.py", "c1/credit.c", "c2/check.py", "c2/ring.h",
                 "c2/dma.h", "irq-lifecycle/check.py", "irq-lifecycle/check-propagation.py"):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(sp.check_output(
            ["git", "-C", repo, "show", f"{series['eth']}:{LAB}/{name}"], timeout=5))
    fixture = runpy.run_path(str(root / "c2/check.py"))
    fixture["write_core"](tree, tmp)
    r0, _ = app["transform"]((tree / series["driver"]).read_bytes(), "R0", "stock")
    driver = tmp / series["driver"]
    driver.parent.mkdir(parents=True, exist_ok=True)
    driver.write_bytes(r0)
    for guarded in (0, 1):
        if guarded:
            sp.run(["patch", "--batch", "--forward", "--fuzz=0", "-p1",
                    "-i", HERE / "missed.patch"], cwd=tmp, check=True)
        fixture["prepare_headers"](driver.read_text(), tmp)
        # A mask write follows either every attempt (R0) or only an acceptance.
        if guarded:
            replace_once(tmp / "host.h", "assert(completed == armed + 1);",
                         "assert(accepts == armed + 1);")
        binary = tmp / "probe"
        sp.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                "-Wno-unused-parameter", "-Wno-unused-function", "-DC1=1",
                f"-DGUARDED={guarded}", "-I", tmp, "-I", root / "c2",
                HERE / "missed.c", "-o", binary], check=True, timeout=5)
        sp.run([binary], check=True, timeout=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        compare(args.tree, args.repo, Path(work))
