"""Check archived negative controls independently of the single-error gate."""
from pathlib import Path
import json
import os
import re
import subprocess as sp
import sys

from proof import BLOCK, KERNELS, check, classify, sha


def instructions(path, pc, lr):
    result = []
    for address in (pc, lr-4):
        body = sp.check_output([os.environ["CROSS_COMPILE"]+"objdump", "-d",
                                f"--start-address={address}", f"--stop-address={address+4}",
                                path/"vmlinux"], text=True)
        line, = [s for s in body.splitlines() if s.strip().startswith(f"{address:x}:")]
        result.append(" ".join(line.split()))
    check("e5d01214" in result[0] and "sym_prepare_nego" in result[1], "linked code")
    return result


def summarize(archive):
    result = {}
    for case in ("spare_virtio", "spare_lsi", "ref_disk", "ref_virtio"):
        root = archive/case
        run = root/"fault0"
        boot = json.loads((run/"start.json").read_bytes())
        options = json.loads((root/"options.json").read_bytes())
        image = KERNELS["module" if case == "ref_disk" else "dual"]
        check(boot["boot"]["kernel"] == options["kernel"] == image, "kernel")
        check(options["nic"] == "none" and options["bus_disks"] == 5, "isolated")
        check('errno = "122"' in options["spare_rule"] and 'iotype = "write"' in options["spare_rule"]
              and 'sector = "34816"' in options["spare_rule"], "second rule")
        text = (run/"console").read_text()
        pins = {k:sha(run/k) for k in ("console","start.json")}
        row = dict(pins=pins, options=options, options_sha256=sha(root/"options.json"),
                   second_error_observed_by_guest=None, admissible=False)
        if case.startswith("ref_"):
            trace = (root/"trace").read_text()
            row["trace"] = sha(root/"trace")
            row["sectors_at_34816"] = [int(s) for s in re.findall(
                r"WRITE Write \(sector 34816, count (\d+)\)",trace)]
        if case == "ref_disk":
            row["module"] = boot["kit"]["raid1.ko"]
            check(row["module"]=="80152a2a11efe3d8533e129d53fa7cc530615572b16331b442b06cfe0fab04f8","native")
        if "virtio" in case:
            check(pins==json.loads((run/"end.json").read_bytes()),"closure")
            row["return"]=classify(text,True)
        else:
            check("RECOVER-READ" in text and "RR-RETURN" not in text and
                  "Call trace:" in text and "Fatal exception in interrupt" in text and
                  text.count(BLOCK+"  /tmp/got")==3,"negative")
            check("sym_prepare_nego.constprop.0+0x20/" in text and
                  "sym_interrupt+0xd5c/" in text and "00a30614 when read" in text and
                  "r0 : 00a30400" in text,"signature")
            pc,lr = re.search(r"pc : \[<(\w+)>\]\s+lr : \[<(\w+)>\]",text).groups()
            path = root/"elf"
            check(sha(path/"zImage")==image,"image")
            row["elf"]={p.name:sha(p) for p in sorted(path.iterdir())}
            check(row["elf"]["sym_hipd.o"]==sha(archive/"original/elf/sym_hipd.o"),"driver")
            row["exception"]=dict(pc=pc, lr=lr, address="00a30614",
                assembly=instructions(path,int(pc,16),int(lr,16)),
                trace=text.split("Call trace:")[1].strip().splitlines()[0])
        result[case]=row
    a,b=result["spare_virtio"],result["spare_lsi"]
    check(a["pins"]["start.json"]==b["pins"]["start.json"] and
          dict(a["options"],controller=b["options"]["controller"])==b["options"],"pair")
    return result


if __name__=="__main__":
    print(json.dumps(summarize(Path(sys.argv[1])),indent=2,sort_keys=True))
