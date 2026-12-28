#!/usr/bin/env python3
"""Build a lab-only REF observer against a trusted H3/96 build tree."""
import json
from pathlib import Path
import subprocess as sp
import sys
import re

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from build import MD, require, cmd, sha


def run(obj, src, dest):
    config = sha((obj / ".config").read_bytes())
    original = (src / MD / "raid1.c").read_bytes()
    require(config == "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06", "H3 config")
    require(sha(original) == "2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00", "raid1 source")
    dest.mkdir()
    (dest / MD).mkdir(parents=True)
    c = dest / MD / "raid1.c"
    c.write_bytes(original)
    (dest / MD / "rc01.h").write_bytes((HERE / "rc01.h").read_bytes())
    sp.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "DIAG-REF.patch"], cwd=dest, check=True)
    cc, ld = cmd(obj, "o"), cmd(obj, "ko")
    cross = cc[0].removesuffix("gcc")
    old_src = str(Path(cc[-1]).parents[2])
    flags = [s.replace(old_src, str(src)) for s in cc[:-4] if not s.startswith("-Wp,")]
    o = dest / MD / "raid1.o"
    sp.run(flags + ["-fmacro-prefix-map="+str(dest)+"/=", "-c", "-o", o, c], cwd=obj, check=True)
    sp.run([obj/"scripts/mod/modpost", "-M", "-E", "-i", obj/"Module.symvers",
            MD/"raid1.o"], cwd=dest, check=True)
    require((dest/MD/"raid1.mod.c").read_bytes() == (obj/MD/"raid1.mod.c").read_bytes(), "modpost delta")
    sp.run(ld[:-4] + [dest/"full.ko", o] + ld[-2:], cwd=obj, check=True)
    sp.run([cross+"strip", "--strip-debug", "full.ko", "-o", "raid1.ko"], cwd=dest, check=True)

    def read(tool, *args):
        return sp.check_output([cross+tool, *args], cwd=dest, text=True)

    def imports(name):
        return {s.split()[-1] for s in read("nm", "-u", name).splitlines()}

    providers = {s.split()[1]: s.split()[2] for s in (obj/"Module.symvers").read_text().splitlines()}
    new = imports("raid1.ko") - imports(obj/MD/"raid1.ko")
    require(all(providers[s] == "vmlinux" for s in new), "unexpected import")
    asm = read("objdump", "-dr", "raid1.ko")
    (dest/"raid1.S").write_text(asm)
    require("R_ARM_CALL\tmemcmp" in asm and "rc01_push" in asm, "comparison code")
    report = dict(config=config, build_id=re.search("Build ID: ([0-9a-f]{40})",
                  read("readelf", "-n", "raid1.ko"))[1],
                  new_imports=sorted(new), sums={str(p): sha((dest/p).read_bytes())
                  for p in (MD/"raid1.c", MD/"rc01.h", MD/"raid1.o", "raid1.ko", "raid1.S")},
                  size=read("size", "raid1.ko").splitlines()[1].split()[:3])
    (dest/"diag.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    print(report)


if __name__ == "__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:]))
