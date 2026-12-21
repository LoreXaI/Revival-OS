# SPDX-License-Identifier: GPL-3.0-or-later
"""Linux host regression for the synthetic channel fixture. No external targets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

CASES = {"base": (0, True), "nested": (0, True),
         "child-error": (17, True), "gap": (0, False)}
ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "channel.c"


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def check(row, name):
    rc, coverage = CASES[name]
    n = 0 if name == "base" else 2
    require(row["case"] == name and row["status"] == rc and
            row["covered"] is coverage, "completion")
    require(row["direct_spawn"] == row["direct_wait"] == n and
            row["receipts"] == n - int(name == "gap"), "receipts")
    require(row["pending"] == [0, n, 0] and row["early_credit"] == 0,
            "pending or credited before reap")
    children = row["reaped_children_us"]
    direct = row["sum_direct_wait_us"]
    require(abs(children - direct) <= 2 * n, "cumulative vs separate waits")
    require(min(children, direct) >= 4000*n - 2*n, "nested work missing")
    require(row["channel_self_us"] >= 3998, "own CPU missing")
    total = row["user_us"] + row["system_us"]
    require(total >= row["channel_self_us"] + children - 2,
            "terminal usage does not include tree")
    expected = total if coverage and not rc else None
    require(row["accepted_tree_us"] == expected, "ineligible or double counted")


def verify(report):
    require(report["source_sha256"] == hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            "fixture hash")
    require(set(report["plain"]) == set(report["traced_creations"]) == set(CASES),
            "cases missing")
    for name in CASES:
        check(report["plain"][name], name)
        expected = 1 if name == "base" else 5
        require(report["traced_creations"][name] == expected, "creation count")


def run():
    report = dict(plain={}, traced_creations={},
                  source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                  host_arch=os.uname().machine, clk_tck=os.sysconf("SC_CLK_TCK"))
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        env = dict(os.environ, LC_ALL="C", TMPDIR=folder)
        exe = Path(folder) / "channel"
        subprocess.run(["cc", "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror",
                        "-pedantic", SOURCE, "-o", exe], env=env, check=True)
        for trace in (False, True):
            for name in CASES:
                args = [exe, name]
                if trace:
                    args = ["strace", "-f", "-qq", "-c", "-e",
                            "trace=clone,clone3,fork,vfork"] + args
                result = subprocess.run(args, env=env, text=True, capture_output=True)
                require(result.returncode == int(name in ("gap", "child-error")),
                        "unexpected fixture exit")
                row = json.loads(result.stdout)
                if not trace:
                    check(row, name)
                    report["plain"][name] = row
                    continue
                count = 0
                for line in result.stderr.splitlines():
                    fields = line.split()
                    if fields and fields[-1] in {"fork", "vfork", "clone", "clone3"}:
                        require(len(fields) in (5, 6), "unsupported strace format")
                        count += int(fields[3]) - (int(fields[4]) if len(fields) == 6 else 0)
                report["traced_creations"][name] = count
    verify(report)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", type=Path)
    opt = cli.parse_args()
    if opt.verify:
        verify(json.loads(opt.verify.read_bytes()))
        print("PASS")
    else:
        print(json.dumps(run(), sort_keys=True, indent=2))
