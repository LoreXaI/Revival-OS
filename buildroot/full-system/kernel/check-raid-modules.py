#!/usr/bin/env python3
"""Check the MD module ABI and depmod closure, optionally against a p1 readback."""

import argparse
import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
module_info = runpy.run_path(str(HERE.parent / "direct-rootfs1/pack.py"))["module_info"]
PERSONALITIES = ("raid0", "raid1", "raid10", "raid456")
LCD_R4_CORE = {
    "6.12.119-lcd-lab-revival-direct-services": "49d31b9489efe34fa69d70c2446d51f668d745d18bfd0eda290f3286a409247f",
    "6.12.119-lcd-net-revival-direct-services": "1cabb0891cdc4b00979b3e32eff8a17cdd383b35e37c844aa521cb2ade30c53b",
}


def check(tree, lcd_r4=False):
    indexed = {}
    for line in (tree / "modules.dep").read_text().splitlines():
        path, deps = line.split(":", 1)
        name = Path(path).stem.replace("-", "_")
        if name in indexed or not path.startswith(("kernel/", "extra/")) or ".." in Path(path).parts:
            raise ValueError(f"invalid or duplicate module index entry: {path}")
        indexed[name] = path, deps.split()
    closures = {}

    def visit(name, pending=()):
        if name in closures:
            return closures[name]
        if name not in indexed or name in pending:
            raise ValueError(f"missing or cyclic dependency: {name}")
        path, deps = indexed[name]
        module = tree / path
        if module.is_symlink() or not module.is_file():
            raise ValueError(f"missing module: {path}")
        info = module_info(module)
        if info.get("name") != name or info.get("vermagic") != f"{tree.name} ARMv5 p2v8":
            raise ValueError(f"wrong module or ABI: {path}")
        required = set()
        for dep in filter(None, info["depends"].split(",")):
            required.update(visit(dep.replace("-", "_"), (*pending, name)))
        if set(deps) != required or len(deps) != len(required):
            raise ValueError(f"modules.dep does not match the dependencies of {path}")
        # BusyBox modprobe processes the depmod list in reverse order.
        loaded = set()
        for dep in reversed(deps):
            dep_name = Path(dep).stem.replace("-", "_")
            if not closures[dep_name] - {dep} <= loaded:
                raise ValueError(f"invalid dependency order in modules.dep for {path}")
            loaded.add(dep)
        closures[name] = required | {path}
        return closures[name]

    for name in PERSONALITIES:
        visit(name)
    if "md_mod" not in closures:
        raise ValueError("missing MD core")
    if lcd_r4:
        core = tree / indexed["md_mod"][0]
        if hashlib.sha256(core.read_bytes()).hexdigest() != LCD_R4_CORE.get(tree.name):
            raise ValueError(f"expected the qualified r4 LCD MD core: {core}")
    print(f"PASS {tree.name} MD personalities and dependencies ({len(closures)} modules)")


def readback(tree, image):
    with tempfile.TemporaryDirectory() as work:
        for path in tree.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(tree)
            output = Path(work) / "readback"
            subprocess.run(["debugfs", "-R", f"dump /lib/modules/{tree.name}/{relative} {output}", image],
                           check=True, capture_output=True)
            if output.read_bytes() != path.read_bytes():
                raise ValueError(f"p1 readback differs: {relative}")
            output.unlink()
    print(f"PASS complete {tree.name} module tree readback from {image}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("--image", type=Path)
    parser.add_argument("--lcd-r4", action="store_true", help="require the qualified 1.91-rc1 r4 LCD MD core")
    args = parser.parse_args()
    check(args.tree, args.lcd_r4)
    if args.image:
        readback(args.tree, args.image)
