#!/usr/bin/env python3
"""Replay in a fresh directory. Reject offsets, partial matches and stale manifests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "guards"))
from split import DRIVER, series

ETH = "389ded37b221669903200be7f369efce8482325c"
MEM = "29214f170259a58575da8ffac3a038b355db3cd1"
E = "kernel/patches/6.12/ethernet/experiments/"
M = "tools/kirkwood-sim/mem01"
C0 = "docs/evidence/v1.91-rc1/tools/ethernet/c0/overlay.py"
BASE = "r4-firmware"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(commit, path):
    return subprocess.check_output(["git", "-C", HERE, "show", commit + ":" + path])


def apply(data, delta, reverse=False):
    with tempfile.TemporaryDirectory() as work:
        target = Path(work) / DRIVER
        target.parent.mkdir(parents=True)
        target.write_bytes(data)
        log = subprocess.check_output(["patch", "--batch", "--fuzz=0", "-p1",
                                       "-R" if reverse else "--forward"],
                                      input=delta, cwd=work, env=dict(os.environ, LC_ALL="C"))
        if log != f"patching file {DRIVER}\n".encode():
            raise ValueError(log)
        return target.read_bytes()


def generate(stock, out):
    out.mkdir()
    raw = stock.read_bytes()
    if digest(raw) != "4342e279b6d1f2013d977bc9ff2423d9b1600cd8eba54c89fd0b28040e28737b":
        raise ValueError("stock driver mismatch")
    sources = {BASE: raw}
    records = {BASE: dict(sha256=digest(raw), parent=None, lab=False, flags=[])}
    (out / (BASE + ".c")).write_bytes(raw)

    def step(name, parent, filename, delta, lab=False, flags=(), generated=None):
        data = sources[parent]
        after = apply(data, delta) if generated is None else generated
        if generated is None and apply(after, delta, True) != data:
            raise ValueError("rollback " + name)
        sources[name] = after
        records[name] = dict(parent=parent, file=filename, file_sha256=digest(delta),
                             sha256=digest(after), lab=lab, flags=list(flags),
                             undo="regenerate parent" if generated is not None else "patch -R -F0 -p1")
        (out / (name + ".c")).write_bytes(after)

    refs = {"C1": (ETH, E + "c1-mv643xx-native-tx-credit.patch"),
            "C2": (ETH, E + "c2-mv643xx-native-refill-credit.patch"),
            "H-to-R1": (MEM, M + "/patches/H-to-R1.patch")}
    for name, parent, file in [
            ("C1", BASE, "C1"), ("R0", "C1", "C2"), ("H1", "R0", "H1"),
            ("H2", "H1", "H2"), ("H3", "H2", "H3"), ("ETH-H", "H3", "H4"),
            ("R1", "ETH-H", "H-to-R1"), ("R1B", "ETH-H", "H-to-R1B")]:
        filename = "patches/" + file + ".patch"
        delta = (HERE / filename).read_bytes()
        if file in refs and git(*refs[file]) != delta:
            raise ValueError("origin mismatch " + file)
        step(name, parent, filename, delta, name == "R1B")

    mem = out / "mem"
    (mem / "patches").mkdir(parents=True)
    (mem / "driver").mkdir()
    for path in ["patches/" + n + ".patch" for n in ("H", "R1", "R1B", "H-to-R1")] + [
            "driver/shim.h", "driver/host.c"]:
        (mem / path).write_bytes(git(MEM, M + "/" + path))
    for k, s in series(out / "R0.c", mem, out / "split").items():
        if sources["ETH-H" if k == "H" else k] != s.encode():
            raise ValueError("standalone mismatch " + k)
    for p in (out / "split").glob("*.patch"):
        if (HERE / "patches" / p.name).read_bytes() != p.read_bytes():
            raise ValueError("split mismatch " + p.name)

    generator = git(ETH, C0)
    (out / "overlay.py").write_bytes(generator)
    for parent, key in [(BASE, "r4"), ("C1", "c1"), ("R0", "c2")]:
        result = out / ("overlay-" + key)
        subprocess.run([sys.executable, "-B", out / "overlay.py", key,
                        out / (parent + ".c"), result], check=True)
        step(key + "-C0", parent, C0, generator, True, ["IRQ_DIAG"], result.read_bytes())
    t0 = E + "t0-mv643xx-c2-poll-time.patch"
    step("ETH-T0", "c2-C0", t0, git(ETH, t0), True, ["IRQ_DIAG", "T0"])
    mt = M + "/patches/MEM-T0-R0.patch"
    step("MEM-T0", "ETH-T0", mt, git(MEM, mt), True, ["IRQ_DIAG", "T0", "MEM_T0"])
    for parent in ("R1", "R1B"):
        name = parent + "-hist"
        file = "lab/" + name + ".patch"
        step(name, parent, file, (HERE / file).read_bytes(), True)
    return dict(eth=ETH, mem=MEM, driver=DRIVER,
                board="inventory/inventory.json", apply="patch --batch --forward -F0 -p1",
                scope="separate private trees, one profile per build",
                origin={k: v[0] + ":" + v[1] for k, v in refs.items()},
                profiles=records)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stock", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--print-manifest", action="store_true")
    args = cli.parse_args()
    result = generate(args.stock, args.out)
    if args.print_manifest:
        print(json.dumps(result, indent=2))
    elif result != json.loads((HERE / "manifest.json").read_text()):
        raise ValueError("manifest mismatch")
