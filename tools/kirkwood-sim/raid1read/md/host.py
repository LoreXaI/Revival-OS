#!/usr/bin/env python3
"""Exercise real RR-LBA guards and dispatch with mock MD, block and RCU state."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from verify import PIN, HERE, require, digest, apply, MD, MODULES

root = Path(sys.argv[1]) / MD  # 6.12.119 after 0009 or 0011
candidate = Path(sys.argv[2]) / "buildroot/board/ts419/patches/linux"
manifest = Path(sys.argv[2]) / MODULES
require(digest(manifest) == PIN['modules'], 'manifest')
meta = json.loads(manifest.read_text())
require(digest(HERE / 'RR-LBA.patch') == PIN['RR-LBA.patch'], 'RR-LBA')
with tempfile.TemporaryDirectory() as d:
    tree = Path(d)
    (tree / MD).mkdir(parents=True)
    file = tree / MD / "raid1.c"
    file.write_bytes((root / "raid1.c").read_bytes())
    if digest(file) != PIN["rr"]:
        if digest(file) == meta["sources"]["raid1.c"]:
            for key, name in (("0010", "LDMIA"), ("0011", "U")):
                delta, = candidate.glob(key + "-*.patch")
                require(digest(delta) == meta["patches"][name], name)
                apply(tree, delta)
        require(digest(file) == meta["variants"]["LDMIA-U"]["raid1"]["source"], "LDMIA-U")
        apply(tree, HERE / "RR-LBA.patch")
    require(digest(file) == PIN["rr"], "experiment")
    require(digest(root / "md.h") == PIN["md.h"], "md.h")
    header = (root / "md.h").read_text()
    source = file.read_text()
    def section(text, a, b):
        start = text.index(a)
        return text[start:text.index(b, start)]
    code = section(header, "enum flag_bits {", "static inline int is_badblock")
    code += section(source, "static bool rdev_in_recovery(", "static int choose_bb_rdev(")
    code += section(source, "static bool rdev_readable(", "struct read_balance_ctl {")
    code += section(source, "static int read_balance(", "static void wake_up_barrier(")
    (tree / "decision.h").write_text(code)
    subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-std=c11",
                    "-I", d, str(HERE / "model.c"), "-o", "host"], cwd=d, check=True)
    subprocess.run(["./host"], cwd=d, check=True)
