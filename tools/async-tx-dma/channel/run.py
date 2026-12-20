#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read two completed LCD trees, replay Linux excerpts on the host. No writes in O=."""
import argparse
import csv
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory
from extract import HERE, assemble

UNITS = ("crypto/async_tx/async_tx", "crypto/async_tx/async_memcpy",
         "crypto/async_tx/async_xor", "crypto/async_tx/async_pq",
         "crypto/async_tx/async_raid6_recov", "drivers/md/raid5",
         "drivers/dma/dmaengine", "drivers/dma/mv_xor")
CALLS = re.compile(r"\b(?:dmaengine_get|dma_find_channel|__async_tx_find_channel|async_tx_submit|"
                   r"async_memcpy|async_xor_offs|async_xor_val_offs|async_gen_syndrome|"
                   r"async_syndrome_val|async_raid6_\w+_recov|async_trigger_callback|"
                   r"dma_async_device_register|dma_run_dependencies|dmaengine_unmap_put)\b")


def need(cond, message):
    if not cond:
        raise ValueError(message)


def checksum(path):
    return sha256(path.read_bytes()).hexdigest()


def command(argv, timeout=30):
    return sp.check_output(argv, timeout=timeout, text=True, env=dict(os.environ, LC_ALL="C"))


def replay(src, obj, output, side):
    with TemporaryDirectory(prefix="async-tx-") as dirname:
        temp = Path(dirname)
        source, ledger = assemble(src, obj, temp)
        binary = temp/"cases"
        results = []
        for flags in (["-O0"], ["-O2", "-fsanitize=undefined", "-fno-sanitize-recover=all"]):
            command(["cc", "-std=gnu11", "-fno-strict-aliasing", "-Werror=implicit-function-declaration",
                     "-I", HERE, *flags, source, "-o", binary])
            results.append(command([binary], 8))
        need(results[0] == results[1], "optimization-dependent unit results")
        rows = list(csv.DictReader(io.StringIO(results[0]), delimiter="\t"))
        need(all(row["profile"] == side for row in rows), "profile mismatch")
        index = {r["case"]:r for r in rows}
        need(len(index) == len(rows) == 42, "case inventory")
        for case in ("page", "P-2", "P-3", "drain-copy", "PQ-check", "D+Q",
                     "RAID5-3", "RAID5-4", "RAID5-missing"):
            need(int(index[case]["done"]) == int(side=="ON"), case+" differential")
        for case in ("D+D", "D+P", "PQ-gen", "PQ-update", "Q-only-check", "skip-copy", "RAID5-discard"):
            need(index[case]["done"] == "0", "ineligible "+case)
        need(index["existing-compatible-dependency"]["done"]=="2", "dependency override")
        need(index["two-providers-one-cpu"]["done"]==("3" if side=="ON" else "0"), "UP table")
        need(index["RAID5-RMW"]["done"]==("3" if side=="ON" else "0"), "read-modify-write")
        errors = {r["case"]:r["outcome"] for r in rows if r["outcome"]!="ok"}
        need(errors == ({"partial-after-submit":"panic-intercepted-no-retry",
                         "persistent-XOR-refusal":"guard-stop-no-progress"} if side=="ON" else {}),
             "failed-state inventory")
        report = output/(side+".tsv")
        report.write_text(results[0])
        ledger.update(test_sha256=checksum(report), non_success=errors, cases=len(rows))
        return ledger


def function(pp, name):
    # Declarations do not contain a brace. These two definitions have no leading attributes.
    result = re.search(r"\b"+name+r"\s*\([^;{}]*\)\s*\{(.*?)^\}", pp, re.M | re.S)
    need(result, name+" definition not found")
    return " ".join(result[1].split())


def sources(src):
    files = ("drivers/md/raid0.c", "drivers/md/raid1.c", "drivers/md/raid10.c",
             "drivers/dma/dmatest.c", "include/linux/dmaengine.h", "include/linux/async_tx.h",
             "drivers/dma/mv_xor.h", "drivers/dma/Kconfig", "block/bio.c")
    fingerprints={rel:checksum(src/rel) for rel in files+tuple(path+".c" for path in UNITS)}
    driver = (src/"drivers/dma/mv_xor.c").read_text()
    uses = [row.strip() for row in driver.splitlines() if "mv_xor_engine_count" in row]
    need(uses == ["static unsigned int mv_xor_engine_count;",
                  "if (mv_xor_engine_count >= max_engines)"], "revisit engine limit")
    capabilities = re.findall(r"dma_cap_set\((\w+), cap_mask\)", driver)
    need(capabilities == ["DMA_MEMCPY","DMA_XOR","DMA_INTERRUPT"], "fixture capability mismatch")
    need("dma_dev->max_xor = 8;" in driver and
         not re.search(r"\b(?:copy_align|xor_align)\b",driver), "revisit provider bounds")
    names = sp.check_output(["rg", "-j1", "--no-config", "--no-ignore", "--no-heading",
                             "--with-filename", "--color=never", "-n", "-g", "*.[ch]",
                             r"\basync_memcpy\s*\(", "."],
                            cwd=src, text=True, errors="replace", timeout=120)
    entries = []
    for row in sorted(names.splitlines()):
        file, line, code = row.split(":",2)
        entries.append(dict(path=file.removeprefix("./"), line=int(line), match=code.strip()))
    need(any(e["path"]=="drivers/md/raid5.c" for e in entries), "incomplete site census")
    return dict(sha256=fingerprints, engine_counter=uses, capabilities=capabilities, memcpy_text=entries)


def topology(obj):
    blob = obj/"arch/arm/boot/dts/marvell/kirkwood-ts419-6282.dtb"
    tree = command([obj/"scripts/dtc/dtc", "-q","-I","dtb","-O","dts", blob])
    found = {}
    for m in re.finditer(r"^([ \t]*)(xor@[\da-f]+) \{\n(.*?)^\1\};",tree,re.M|re.S):
        body=m[3]
        need('compatible = "marvell,orion-xor";' in body and 'status = "okay";' in body, "DT node")
        found[m[2]]=[int(s,0) for s in re.findall(r"\binterrupts = <(\w+)>;",body)]
    need(found=={"xor@60800":[5,6],"xor@60900":[7,8]}, "unexpected XOR nodes")
    return dict(dtb_sha256=checksum(blob), node_interrupt_cells=found)


def arm(obj, side, output):
    report = {}
    detail = []
    for path in UNITS:
        unit = obj/(path+".o")
        pre = obj/(path+".i")
        dis = command([os.environ["CROSS_COMPILE"]+"objdump", "-dr", unit])
        need("elf32-littlearm" in dis, "expected ARM object")
        calls = {}
        current = ""
        for row in dis.splitlines():
            match = re.match(r"[0-9a-f]+ <([^>]+)>:", row)
            if match:
                current = match[1]
            if "R_ARM_" in row:
                call = CALLS.search(row)
                if call:
                    calls.setdefault(current,[]).append(call[0])
        raw = pre.read_text()
        # Erase line markers only, never infer an executed call from a header declaration.
        pp = re.sub(r"^#.*$", "", raw, flags=re.M)
        report[path] = dict(object_sha256=checksum(unit), calls=calls,
                            pp_symbol_mentions=sorted(set(CALLS.findall(pp))))
        if path=="crypto/async_tx/async_tx":
            selector = function(pp, "__async_tx_find_channel")
            init = function(pp, "async_tx_init")
            lines = [row for row in dis.splitlines() if "R_ARM_" in row and CALLS.search(row)]
            need(bool(re.search(r"\bdma_find_channel\s*\(",selector))==(side=="ON"), "lookup preprocess")
            need(bool(re.search(r"\bdmaengine_get\s*\(",init))==(side=="ON"), "get preprocess")
            need(("dma_find_channel" in calls.get("__async_tx_find_channel", []))==(side=="ON"),
                 "lookup relocation")
            need(any("dmaengine_get" in names for names in calls.values())==(side=="ON"),
                 "client relocation")
            detail.extend([selector, init])
            if side=="OFF":
                stub = function(pp, "async_dma_find_channel")
                need("return" in stub and "0" in stub, "missing NULL stub")
                detail.append(stub)
            detail.extend(re.findall(r"^[0-9a-f]+ <(?:__async_tx_find_channel|async_tx_init|init_module)>:"
                                     r".*?(?=\n\n|\Z)", dis, re.M | re.S))
            detail.extend(lines)
        if path=="drivers/md/raid5":
            for name in ("async_memcpy","async_xor_offs","async_gen_syndrome","async_syndrome_val"):
                need(name in pp and any(name in values for values in calls.values()), "MD call "+name)
        if path.startswith("crypto/async_tx/async_") and path.rsplit("/",1)[1] in (
                "async_xor","async_memcpy","async_pq"):
            need(any("__async_tx_find_channel" in values for values in calls.values()), "selector "+path)
    (output/(side+".arm.txt")).write_text("\n".join(line.rstrip() for line in
        "\n".join(detail).splitlines())+"\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="contains src, OFF, ON")
    parser.add_argument("out", type=Path, help="new directory outside build tree")
    args = parser.parse_args()
    need(__debug__, "requires enabled Python assertions")
    build = args.work.resolve()
    out = args.out.resolve()
    need(not out.is_relative_to(build), "do not write into the build tree")
    out.mkdir(parents=True)
    evidence = dict(compiler=command(["cc", "--version"]).splitlines()[0], source=sources(build/"src"),
                    scripts={name:checksum(HERE/name) for name in
                             ("extract.py","provider.h","stripe.h","cases.h","run.py")}, profiles={})
    for side in ("OFF","ON"):
        obj=build/side
        row = replay(build/"src", obj, out, side)
        row["config_sha256"]=checksum(obj/".config")
        row["generated_sha256"]=checksum(obj/"include/generated/autoconf.h")
        row["arm"]=arm(obj,side,out)
        row["topology"]=topology(obj)
        evidence["profiles"][side]=row
    left, right = evidence["profiles"].values()
    need(left["slices"]==right["slices"], "source drift")
    need(set(left["switches"]) ^ set(right["switches"]) == {"#define CONFIG_ASYNC_TX_DMA 1"},
         "unexpected derived switch change")
    (out/"report.json").write_text(json.dumps(evidence,sort_keys=True,indent=2)+"\n")


if __name__=="__main__":
    main()
