#!/usr/bin/env python3
"""Replay pinned Ethernet controls in private temporary directories, without any device."""
import argparse
import csv
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile

from apply import HERE, PIN, TARGETS, digest, install, need, read_series, transform

E = "tools/ethernet-consolidation"
D = "docs/evidence/v1.91-rc1/tools/ethernet"
MAINLINE = "1e61db4fe7c354e8414e0ea90424301678ab0d41"
TIP = "3568530a2f1c3d6945a3d4ea8e29ddba96952bb96301c607deb745468167e6d4"


def run(*cmd, **kwargs):
    return sp.check_output(cmd, timeout=180, **kwargs)


def python(path, *args, **kwargs):
    return run(sys.executable, "-B", path, *args, **kwargs)


def matrix():
    cases = {}
    for option, args, expected in (("driver", [], 60),
                                   ("R0", ["--selected", "R0"], 92),
                                   ("ETH-H", ["--selected", "ETH-H"], 92),
                                   ("R1", ["--selected", "R1"], 92),
                                   ("R1+R0", ["--selected", "R1", "--tx-shift"], 124)):
        tsv = python(HERE / "bench/plan.py", *args)
        rows = list(csv.DictReader(tsv.decode().splitlines(), delimiter="\t"))
        need(len(rows) == expected, option)
        order = ["R0", "ETH-H", "R1", "ETH-H", "R0"]
        expected_driver = [(str(i), name, load, str(rep), "fixed")
                           for i, name in enumerate(order, 1)
                           for load in ("upload", "download-ack", "bidir", "light")
                           for rep in range(1, 4)]
        need([(r["step"], r["image"], r["load"], r["replicate"], r["stack"])
              for r in rows if r["compare"] == "driver"] == expected_driver, "driver")
        samba = [(name, load, str(rep), str(j), stack)
                 for name in ([] if option == "driver" else option.split("+"))
                 for load in ("SMB", "SMB+NFS8", "SMB+NFS-free", "SMB+two-clients")
                 for rep in range(1, 5)
                 for j, stack in enumerate(("fixed", "B") if rep in (1, 4) else ("B", "fixed"), 1)]
        need([(r["image"], r["load"], r["replicate"], r["order"], r["stack"])
              for r in rows if r["compare"] == "Samba"] == samba, "Samba")
        cases[option] = {"rows": expected, "sha256": digest(tsv)}
    return cases


def stages(work, manifest, profiles, tree):
    shadow = work / "shadow"
    path = shadow / manifest["driver"]
    path.parent.mkdir(parents=True)
    alias = work / "alias"
    stock = (tree / manifest["driver"]).read_bytes()
    alias.write_bytes(stock)
    os.link(alias, path)
    need("#define NAPI_POLL_WEIGHT 64" in (tree / "include/linux/netdevice.h").read_text(),
         "NAPI weight")
    transitions = {}
    for start, key in TARGETS.items():
        src = (profiles / (key + ".c")).read_bytes()
        for end, dest in TARGETS.items():
            output, report = transform(src, end, start)
            need(output == (profiles / (dest + ".c")).read_bytes(), "profile " + end)
            transitions[start + ">" + end] = len(report["actions"])
        if start != "stock":
            for marker in (b"TX_CREDIT = 64, TX_QUANTUM = 16, REFILL_CREDIT = 64",
                           b"set_rx_coal(mp, 250);", b"set_tx_coal(mp, 0);",
                           b"#define DEFAULT_RX_QUEUE_SIZE\t128"):
                need(marker in src, "control " + str(marker))
    start = "stock"
    for end in ("R0", "H3", "ETH-H", "R1", "ETH-H", "H3", "R0", "stock"):
        install(shadow, end, start)
        need(alias.read_bytes() == stock, "hardlink changed")
        start = end
    for data, cause in ((stock, "mismatched starting profile"), (stock + b"\n", "unknown or intermediate driver"),
                        ((profiles / "H2.c").read_bytes(), "unknown or intermediate driver")):
        path.write_bytes(data)
        try:
            install(shadow, "R1", "ETH-H")
        except ValueError as exc:
            need(str(exc) == cause and path.read_bytes() == data, cause)
        else:
            raise ValueError("expected rejection")
    return transitions


def irq(tools, profiles, tree, work):
    c1 = runpy.run_path(str(tools / "c1/check.py"))
    upstream = (tree / "net/core/netpoll.c").read_text()
    model = (tools / "irq-lifecycle/propagation.c").read_text()
    shim = model.replace("struct net_device { int unused;", "struct net_device { int irq;")
    shim = shim.replace("struct napi_struct { bool scheduled, missed;",
                        "struct napi_struct { bool scheduled, missed; unsigned state;"
                        " int (*poll)(struct napi_struct *, int);")
    shim = shim.replace("int main(void)", "int run_original_suite(void)")
    folder = work / "irq"
    folder.mkdir()
    c1["write_core"](tree, folder)
    (folder / "orion-shim.h").write_text(shim)
    report = {}
    for name in ("R0", "H3", "ETH-H", "R1"):
        driver = (profiles / (name + ".c")).read_text()
        trace = c1["run_orion"](driver, folder)
        parts = [text[text.index(start):].split("\n}", 1)[0] + "\n}\n" for text, start in
                 [(driver, "static void mv643xx_eth_netpoll("),
                  (upstream, "static void poll_one_napi(")]]
        (folder / "netpoll.h").write_text("".join(parts))
        expected = int(name != "R0")
        binary = folder / "test-netpoll"
        run(*c1["CC"], "-DSTAGE_R4", "-DRETRY=" + str(expected),
            "-I", folder, HERE / "netpoll.c", "-o", binary)
        need(run(binary).strip() == str(expected).encode(), "netpoll")
        report[name] = dict(rows=len(trace.splitlines()), orion_sha256=digest(trace.encode()),
                            netpoll_sha256=digest("".join(parts).encode()), zero_keeps_retry=expected)
        need(report[name]["orion_sha256"] == report["R0"]["orion_sha256"], "Orion divergence")
    return report


def allocation(profiles, work):
    result = {}
    for name in ("ETH-H", "R1"):
        driver = (profiles / (name + ".c")).read_text()
        start = driver.index("static struct sk_buff *mem01_get_skb(")
        helper = driver[start:driver.index("static int rxq_refill(", start)]
        (work / "allocator.h").write_text(helper)
        for align in (0, 2):
            binary = work / "test-allocator"
            run("cc", "-std=gnu11", "-O1", "-Werror", "-Wall", "-Wextra", "-no-pie",
                "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                "-DNET_IP_ALIGN=" + str(align), "-DR1=" + str(int(name == "R1")),
                "-I", work, HERE / "alloc.c", "-o", binary)
            bits = int(run(binary))
            need(bits == (2 if name == "R1" and align == 2 else 0), "allocator context")
            result[name + "-align" + str(align)] = dict(
                cases=24, helper_sha256=digest(helper.encode()),
                napi_contexts=[index for index in range(8) if bits & (1 << index)])
    return result


def suite(repo, tree, mainline, work):
    manifest = read_series()
    need(digest(mainline.read_bytes()) == TIP, "mainline snapshot")
    git = ["git", "-C", run("git", "-C", repo, "rev-parse", "--show-toplevel").decode().strip()]
    gitdir = run(*git, "rev-parse", "--absolute-git-dir").decode().strip()
    for commit, paths in [(manifest["source"], [E]),
                          (manifest["eth"], [D + "/" + s for s in
                           ("c1", "c2", "check-c2-refill.py", "irq-lifecycle")] +
                           ["kernel/patches/6.12/ethernet/experiments"])]:
        run("tar", "-xf", "-", "-C", work, input=run(*git, "archive", commit, *paths))
    base, tools = work / E, work / D
    raw = (base / "manifest.json").read_bytes()
    need(digest(raw) == manifest["upstream_manifest_sha256"], "manifest")
    for key, row in manifest["profiles"].items():
        need(json.loads(raw)["profiles"][key] == row and not row["lab"] and not row["flags"], key)
        if "file" in row:
            need((base / row["file"]).read_bytes() == (HERE / row["file"]).read_bytes(), key)
    for name, sha in manifest["bench"].items():
        need((base / "bench" / name).read_bytes() == (HERE / "bench" / name).read_bytes()
             and digest((HERE / "bench" / name).read_bytes()) == sha, name)
    profiles = work / "profiles"
    stock = tree / manifest["driver"]
    python(base / "series.py", stock, profiles, env=dict(os.environ, GIT_DIR=gitdir))
    result = dict(series_sha256=PIN, mainline=MAINLINE, mainline_driver_sha256=TIP,
                  scope="offline host fixtures only", fit_allowed=False,
                  transitions_patch_count=stages(work, manifest, profiles, tree),
                  worksheets=matrix(), allocation=allocation(profiles, work), matches={})
    for match, cmd in [
            ("guards/host.json", [base / "guards/check.py", profiles / "R0.c", profiles / "mem"]),
            ("upstream/host.json", [base / "upstream/replay.py", stock, mainline,
                                    profiles / "mem", work / "net"]),
            ("c2.txt", [tools / "c2/check.py", tree])]:
        print("Checking", match, flush=True)
        data = python(*cmd)
        need(data == (base / match).read_bytes(), "fixture divergence " + match)
        result["matches"][match] = digest(data)
        if match == "guards/host.json":
            result["guards"] = {k: v for k, v in json.loads(data).items() if not k.startswith("R1B")}
        elif match == "upstream/host.json":
            result["upstream"] = {version: {name: {k: v for k, v in row.items()
                                                   if k not in ("mtu_reopens", "driver_sha256")}
                                             for name, row in runs.items()}
                                  for version, runs in json.loads(data).items()}
        else:
            result["c2"] = data.decode().splitlines()[6:]
    result["irq"] = irq(tools, profiles, tree, work)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree", type=Path)
    cli.add_argument("mainline", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--repo", type=Path, default=HERE)
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    os.environ.update(LC_ALL="C", PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory(dir=args.out.resolve()) as tmp:
        tempfile.tempdir = tmp
        os.environ["TMPDIR"] = tmp
        report = suite(args.repo.resolve(), args.tree.resolve(), args.mainline.resolve(), Path(tmp))
    (args.out / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print("Ethernet replay OK")
