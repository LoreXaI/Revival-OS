#!/usr/bin/env python3
"""Compare the known ETH-H changes on two unmodified upstream drivers."""
import argparse
import difflib
import json
import subprocess
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from series import apply, digest, DRIVER
from split import retry, dma, lengths, once
from check import check

STOCK = "4342e279b6d1f2013d977bc9ff2423d9b1600cd8eba54c89fd0b28040e28737b"
TIP = "3568530a2f1c3d6945a3d4ea8e29ddba96952bb96301c607deb745468167e6d4"
NAMES = ["U1-preserve-refill", "U2-zero-budget", "U3-defer-timer", "U4-reopen",
         "U5-map", "U6-unmap", "U7-length"]


def edit(s, unit):
    # Split the same known changes at function boundaries, without C1/C2.
    if unit == 7:
        return lengths(s)
    if unit in (5, 6):
        anchor = "static void rxq_deinit("
        return (dma(s).split(anchor)[0] + anchor + s.split(anchor)[1] if unit == 5 else
                s.split(anchor)[0] + anchor + dma(s).split(anchor)[1])
    start, end = {
        1: ("static int rxq_refill(", "/* tx ***"),
        2: ("static int mv643xx_eth_poll(", "static inline void oom_timer_wrapper"),
        3: ("mp->int_mask = INT_EXT;", "static void port_reset("),
        4: ("mv643xx_eth_recalc_skb_size(mp);", "mp->int_mask = INT_EXT;"),
    }[unit]
    a = s.index(start)
    b = s.index(end, a)
    t = retry(s)
    i = t.index(start)
    return s[:a] + t[i:t.index(end, i)] + s[b:]


def cases(units):
    # Stock poll charges TX against the shared budget. Do not demand C2 fairness.
    s = (HERE.parent / "guards/cases.c").read_text()
    s = s[:s.index("\tport.work_tx=1;")] + """
    assert(!blocked_irqs && !contexts);
    stop();
    printf("{\\"bad_dma_publication\\":%d,\\"residual_maps\\":%u,"
           "\\"empty_recovered_slots\\":%d,\\"partial_recovered_slots\\":%d,"
           "\\"timer_after_failed_open\\":%d,\\"retry_after_zero\\":%d,"
           "\\"invalid_put_calls\\":%u,\\"stale_work_on_open\\":%d}\\n",
           bad_map,missing,empty,partial,stale_timer,retry,attempts,stale_work);
}
"""
    for before, after in [
            ("bad_map==(STAGE<2)", f"bad_map=={int(5 not in units)}"),
            ("stale_work==!STAGE", f"stale_work=={int(4 not in units)}"),
            ("missing==(STAGE<2", f"missing==({int(6 not in units)}"),
            ("empty==(STAGE", f"empty==({int(1 in units)}"),
            ("partial==(STAGE", f"partial==({int(1 in units)}"),
            ("stale_timer==!STAGE", f"stale_timer=={int(3 not in units)}"),
            ("retry==!!STAGE", f"retry=={int(2 in units)}")]:
        s = once(s, before, after)
    return s.replace("STAGE<3", str(int(7 not in units)))


def run(code, mem, dest, emit):
    dest.mkdir()
    tests = {"stock": (), "combined": tuple(range(1, 8))}
    for n, label in enumerate(NAMES, 1):
        changed = edit(code, n)
        patch = "".join(difflib.unified_diff(code.splitlines(True), changed.splitlines(True),
                                              "a/" + DRIVER, "b/" + DRIVER)).encode()
        file = dest / (label + ".patch")
        file.write_bytes(patch)
        if emit:
            (HERE / file.name).write_bytes(patch)
        if apply(code.encode(), patch) != changed.encode() or apply(changed.encode(), patch, True) != code.encode():
            raise ValueError(label)
        # Only unmap RX mappings once the validity of published slots is guaranteed.
        tests["U5-plus-U6" if n == 6 else label] = (5, 6) if n == 6 else (n,)
    rows = {}
    for name, units in tests.items():
        if name == "combined":
            s = lengths(dma(retry(code)))
        elif units == (5, 6):
            s = dma(code)
        elif units:
            s = edit(code, units[0])
        else:
            s = code
        if "mem01_" in s:
            raise ValueError(name)
        if len(units) > 1:
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / DRIVER
                target.parent.mkdir(parents=True)
                target.write_text(code)
                patches = [(dest / (NAMES[i-1] + ".patch")).resolve() for i in units]
                subprocess.run(["git", "apply", *patches], cwd=tmp, check=True)
                if target.read_text() != s:
                    raise ValueError("cumulative diff " + name)
                subprocess.run(["git", "apply", "-R", *reversed(patches)], cwd=tmp, check=True)
                if target.read_text() != code:
                    raise ValueError("rollback " + name)
        (dest / (name + ".c")).write_text(s)
        with tempfile.TemporaryDirectory() as work:
            rows[name] = check(s, 0, Path(work), mem, stock_cases=cases(units))
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ["stable", "mainline", "mem", "out"]:
        cli.add_argument(key, type=Path)
    cli.add_argument("--emit", action="store_true")
    args = cli.parse_args()
    args.out.mkdir()
    rows = {}
    for name, path, sha in [("6.12.119", args.stable, STOCK), ("mainline", args.mainline, TIP)]:
        if digest(path.read_bytes()) != sha:
            raise ValueError(name)
        rows[name] = run(path.read_text(), args.mem, args.out / name, name == "mainline" and args.emit)
    for p in (args.out / "mainline").glob("*.patch"):
        if (HERE / p.name).read_bytes() != p.read_bytes():
            raise ValueError(p)
    print(json.dumps(rows, indent=2, sort_keys=True))
