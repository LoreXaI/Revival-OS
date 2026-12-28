# SPDX-License-Identifier: GPL-2.0-only
"""ARM926 userspace, fake registers, deterministic instruction addresses, no hardware."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[3]/"docs/evidence/v1.91-rc1/sata-mv/sim"
CASES = [(0,0),(1,0),(0,1),(1,1),(2,0),(2,1),(4,0),(2,2),(4,4)]
MODES = {0:["reference"],1:["irq_off","irq","irq_tags"],2:["events_off","events"]}
FLAGS = ["-marm","-march=armv5te","-Os","-static","-fno-strict-aliasing","-fno-pie","-no-pie",
         "-Wall","-Werror","-Wno-unused-function","-std=gnu11"]


def insert(src, anchor, before="", after=""):
    if src.count(anchor) != 1:
        raise ValueError(anchor)
    return src.replace(anchor,before+anchor+after)


def prepare(tree, work):
    runpy.run_path(str(LAB/"oracle.py"))["extract"](tree,work)
    src = (work/"driver.h").read_text()
    src = insert(src, "spin_lock(&host->lock);",
        before="#if PROFILE == 1\n enter_irq(1);\n#endif\n")
    src = insert(src, "spin_unlock(&host->lock);",
        after="\n#if PROFILE == 1\n leave_irq(main_irq_cause,pending_irqs,handled);\n#endif\n")
    src = insert(src,"u16 edma_status = le16_to_cpu(response->flags);",
        after="\n#if PROFILE == 2\n PHY(5,21,ap->port_no,tag,edma_status,!!ncq_enabled);\n#endif\n")
    src = insert(src, "ata_qc_complete_multiple(ap, ata_qc_get_active(ap) ^ done_mask);",
        before="""#if PROFILE == 1
        if (level) {
            cur->count[ap->port_no]=(pp->resp_idx-original)&31;
            cur->mask[ap->port_no]=done_mask;
        }
#elif PROFILE == 2
        PHY(5,22,ap->port_no,done_mask,pp->resp_idx);
#endif
""", after="\n#if PROFILE == 2\n PHY(5,23,ap->port_no,done_mask,pp->resp_idx);\n#endif\n")
    src = insert(src, "bool work_done = false;",
                 after="\n#if PROFILE == 1\n unsigned original=pp->resp_idx;\n#endif\n")
    src = insert(src, "ata_qc_complete(qc);",
        before="#if PROFILE == 1\n u32 begin=level==2?stamp():0;\n#endif\n",
        after="\n#if PROFILE == 1\n if(level==2)record_tag(ap->port_no,tag,begin);\n#endif\n")
    (work/"driver.h").write_text(src)
    oracle = (LAB/"oracle.c").read_text().split("static unsigned interrupt(")[0]
    (work/"run.c").write_text(oracle.replace("#include <driver.h>",
                     '#include "fixture.h"\n#include <driver.h>')+'\n#include "window.c"\n')


def paths(log, first, last):
    addresses = []
    opened = False
    result = []
    for line in log.splitlines():
        m = re.search(r'Trace \d+: .*?\[[0-9a-f]+/([0-9a-f]+)/',line)
        if not m:
            continue
        pc = int(m[1],16)
        if pc == first:
            if opened:
                raise ValueError("nesting")
            addresses,opened = [],True
        if pc == last:
            if not opened or not addresses:
                raise ValueError("empty")
            result.append(addresses)
            opened = False
        if opened:
            addresses.append(pc)
    if opened or len(result)!=2 or result[0]!=result[1]:
        raise ValueError("two identical bounded traces required")
    return result[0]


def run(args, work):
    prepare(args.tree,work)
    cases = {f"{a}+{b}":{} for a,b in CASES}
    for profile,modes in MODES.items():
        binary=work/"arm"
        sp.run([args.cc,*FLAGS,"-I",work,"-I",HERE,"-I",LAB,f"-DPROFILE={profile}",
                work/"run.c","-o",binary],check=True)
        nm=sp.check_output(["nm","-n",binary],text=True)
        bounds=[int(re.search(rf"^([a-f0-9]+) . cost_{k}$",nm,re.M)[1],16)
                for k in ("first","last")]
        for mode, name in enumerate(modes):
            for a,b in CASES:
                trace=work/"log"
                lines=sp.check_output([args.qemu,"-cpu","arm926","-one-insn-per-tb",
                    "-d","exec,nochain","-D",trace,binary,str(a),str(b),str(mode)],
                    timeout=15,text=True).splitlines()
                if len(lines)!=2 or lines[0]!=lines[1]:
                    raise ValueError("different counters")
                path=paths(trace.read_text(),*bounds)
                r,w,clocks,size=map(int,lines[0].split())
                cases[f"{a}+{b}"][name]=dict(arm_steps=len(path),
                    code_blocks_32B=len({x//32 for x in path}),mmio_r=r,mmio_w=w,
                    mock_stamps=clocks,record_bytes=size)
    groups={}
    for name in cases["1+0"]:
        def diff(key):
            return sum(cases[k][name][key] for k in ("1+0","0+1"))-cases["1+1"][name][key]
        groups[name]={key:diff(key) for key in ("arm_steps","mmio_r","mmio_w","record_bytes")}
    return dict(schema="sata96-arm-cost-1",cases=cases, two_ports_saved=groups,
        compiler=sp.check_output([args.cc,"-dumpfullversion"],text=True).strip(),
        qemu=sp.check_output([args.qemu,"--version"],text=True).splitlines()[0],
        flags=FLAGS, inputs=runpy.run_path(str(LAB/"oracle.py"))["HASHES"],
        fixture_sha256={f:sha256((HERE/f).read_bytes()).hexdigest() for f in
                        ("measure.py","fixture.h","window.c")},
        limits="Executed ARM instruction slots in a mock. No PCIe, real clock, cache model, DMA, generic IRQ, full callback, kernel locks or physical activation.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree",type=Path)
    cli.add_argument("cc")
    cli.add_argument("qemu")
    with tempfile.TemporaryDirectory() as output:
        print(json.dumps(run(cli.parse_args(),Path(output)),indent=2,sort_keys=True))
