# SPDX-License-Identifier: GPL-3.0-or-later
"""Functional qemu-arm replay. Store fresh output outside the checkout."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess

from build import HERE, audit, digest, need, run
from report import report


def trace(qemu, directory, assembler):
    code = {}
    for name in ("c4", "original", "u32", "u32_pld", "counted"):
        part = assembler.split("<" + name + ">:\n", 1)[1].split("\n\n")[0]
        code[name] = {int(pc,16): int(w,16) for pc,w in
                      re.findall(r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s",part,re.M)}
        need(code[name], name)
    lower = min(min(v) for v in code.values())
    upper = max(max(v) for v in code.values())+4
    log = directory/"trace.log"
    run(*qemu, "-one-insn-per-tb", "-d", "exec,nochain",
        "-dfilter", f"0x{lower:x}+0x{upper-lower:x}", "-D", log, directory/"ram2", "trace-v2")
    pc = Counter(int(a,16) for a in re.findall(
        r"Trace \d+: .*?\[[0-9a-f]+/([0-9a-f]+)/", log.read_text()))
    totals = {name:sum(pc[a] for a in body) for name,body in code.items()}
    need(totals["counted"]==0 and totals["c4"]>0, "unexpected fallback")
    for name in ("original","u32","u32_pld"):
        body = code[name]
        words = list(body.values())
        start = next(a for a,w in body.items() if w & 0xFFF0FFFF == 0xE8B00078)
        pld = name == "u32_pld"
        first = start-8*pld
        width = {"original":9,"u32":15,"u32_pld":17}[name]
        summary = audit(words,name)
        for i in range(width):
            need(pc[first+4*i] == summary["rounds"], "loop count " + name)
        if pld:
            for i in range(width, width+13):
                need(pc[first+4*i] == 1, "tail")
        need(sum(pc[first+4*i] for i in range(width+13*pld))==summary["equal_loop_slots"],
             "loop size " + name)
    return totals


def verify(qemu, directory):
    build = json.loads((directory/"build.json").read_text())
    for name,sha in build["sources"].items():
        need(digest(HERE/name)==sha, name)
    for name,sha in build["files"].items():
        need(digest(directory/name)==sha, name)
    need(not any((directory/name).exists() for name in ("trace.log","verify.txt","dry.txt")),
         "use a fresh build")
    cli = ["nice","-n","19",qemu,"-cpu","arm926"]
    ram = directory/"ram2"
    rejected = subprocess.run([*cli,ram,"bad-mode"],capture_output=True,timeout=10)
    need(rejected.returncode==1 and not rejected.stdout and
         rejected.stderr.startswith(b"RAM2 fail "), "invalid mode")
    checks = run(*cli,ram,"verify-v2")
    (directory/"verify.txt").write_text(checks)
    need(checks == "VERIFY2 18441 73764 56962\n", checks)
    slots = trace(cli, directory, (directory/"asm.txt").read_text())
    raw = subprocess.check_output([*cli,ram,"ram-v2"], timeout=20)
    (directory/"dry.txt").write_bytes(raw)
    dry = report(raw)
    need(dry["rows"]==128 and dry["MiB_per_row"]==4, "dose")
    result = dict(build_sha256=digest(directory/"build.json"),
                  qemu=run(qemu,"--version").splitlines()[0],
                  verify=checks.strip(), bad_mode_rejected=True, equal_body_slots=slots,
                  dry_geometry=dict(rows=dry["rows"],MiB_per_row=dry["MiB_per_row"]))
    (directory/"verify.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(digest(directory/"verify.json"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("qemu", type=Path)
    cli.add_argument("build_dir", type=Path)
    args = cli.parse_args()
    verify(args.qemu.absolute(), args.build_dir.absolute())
