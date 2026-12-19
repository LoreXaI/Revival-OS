"""Inspect private archived NOR copies offline. Print sizes and comparisons only."""
from argparse import ArgumentParser
from pathlib import Path
import runpy

KIT = runpy.run_path(str(Path(__file__).resolve().parents[4] / "kit/preflight-nor.py"))


def check(args):
    read = KIT["read_file"]
    ref = KIT["read_baseline"](args.first, args.second)
    vendor = read(args.vendor, KIT["NOR_BYTES"])
    if len(vendor) != len(ref):
        raise ValueError("short QTS image")
    _, start, _ = KIT["LAYOUT"][1]
    _, root, length = KIT["LAYOUT"][2]
    end = start + KIT["KERNEL_PREFIX"]
    for a, b in ((0, start), (end, root), (root + length, len(ref))):
        if ref[a:b] != vendor[a:b]:
            raise ValueError("protected data differs from archived QTS")
    for i, folder in enumerate(args.pairs):
        kernel, archive = KIT["rescue_pair"](folder, length)
        n = len(KIT["NOR"]["payload"](kernel, 2, 0)[0]) + 64
        if kernel[:n] != ref[start:start+n]:
            raise ValueError("different kernel")
        pad = ref[start+n:end]
        if pad != bytes(len(pad)):
            raise ValueError("expected historical zero padding")
        same = archive == ref[root:root+length]
        if i == 0 and not same:
            raise ValueError("first pair must have historical RootFS1")
        print("kernel_B", n, "zero_pad_B", len(pad), "kit_pad_matches",
              pad == kernel[n:], "historical_rootfs", same)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("vendor", "first", "second"):
        parser.add_argument(name, type=Path)
    parser.add_argument("pairs", type=Path, nargs="+")
    check(parser.parse_args())
