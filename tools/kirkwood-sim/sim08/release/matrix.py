"""Private 12-geometry check with the original no-NIC MD runner."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path

import smoke


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--profile",
        choices=("deadline", "gate", "sectors", "carry", "pressure", "classes"),
        default="gate",
    )
    args = parser.parse_args()
    kernel = smoke.load_kernel(args.tree, smoke.LAB / "images")
    base = Path(__file__).parent
    if args.profile in ("pressure", "classes"):
        base = base / "pressure"
    expected = (base / "images.sha256").read_text().splitlines()
    if (
        sha256(kernel.zimage.read_bytes()).hexdigest() + f"  {args.profile}.img"
        not in expected
    ):
        raise ValueError("expected pinned lab kernel")
    smoke.preflight(kernel)
    args.out.mkdir(mode=0o700)
    with ProcessPoolExecutor(max_workers=4) as pool:
        tasks = [
            pool.submit(smoke.run, name, args.out.resolve(), kernel)
            for name in smoke.CASES
        ]
        for task in tasks:
            task.result()


if __name__ == "__main__":
    main()
