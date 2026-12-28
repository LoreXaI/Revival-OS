#!/usr/bin/env python3
"""Replay trusted Linux 6.12.119 Kbuild commands in a new directory, without installation."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess as sp

HERE = Path(__file__).resolve().parent
MD = Path("drivers/md")
REF = "017fd7f2f4536cc85999a25dcfb543bb4effbc64737bba65c945603f5e0de073"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def cmd(obj, target):
    text = (obj / MD / (".raid1." + target + ".cmd")).read_text().splitlines()[0]
    return shlex.split(text.split(" := ")[1])


def build(obj, src, dest):
    config = sha((obj / ".config").read_bytes())
    require(config == "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06", "H3 config")
    original = (src / MD / "raid1.c").read_bytes()
    require(sha(original) == "2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00", "raid1 source")
    compile_cmd = cmd(obj, "o")
    link = cmd(obj, "ko")
    cross = compile_cmd[0].removesuffix("gcc")
    require(compile_cmd[-4:-1] == ["-c", "-o", "drivers/md/raid1.o"] and
            link[-4:] == ["drivers/md/raid1.ko", "drivers/md/raid1.o", "drivers/md/raid1.mod.o",
                          ".module-common.o"], "unexpected build commands")
    old_src = str(Path(compile_cmd[-1]).parents[2])
    flags = [s.replace(old_src, str(src)) for s in compile_cmd[:-4] if not s.startswith("-Wp,")]
    require("-fno-strict-aliasing" in flags and "-march=armv5te" in flags, "compile flags")
    inputs = ["Module.symvers", "arch/arm/boot/zImage", "vmlinux", "drivers/md/raid1.mod.o",
              ".module-common.o", "scripts/module.lds", "drivers/md/raid1.o", "drivers/md/raid1.ko"]
    result = {"config": config, "source": sha(original), "inputs": {
        name: sha((obj / name).read_bytes()) for name in inputs},
        "compiler": sp.check_output([cross+"gcc", "--version"], text=True).splitlines()[0],
        "modules": {}}
    dest.mkdir()
    for tag in ("REF", "C4", "LDMIA", "BITMAP"):
        d = dest / tag
        (d / MD).mkdir(parents=True)
        c = d / MD / "raid1.c"
        c.write_bytes(original)
        if tag != "REF":
            sp.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE/(tag+".patch")], cwd=d, check=True)
        o = d / "raid1.o"
        full = d / "full.ko"
        ko = d / "raid1.ko"
        sp.run(flags + ["-fmacro-prefix-map="+str(d)+"/=", "-c", "-o", o, c], cwd=obj, check=True)
        sp.run(link[:-4]+[full, o]+link[-2:], cwd=obj, check=True)
        sp.run([cross+"strip", "--strip-debug", full, "-o", ko], check=True)
        if tag == "REF":
            for artifact in (o, full):
                require(artifact.read_bytes() == (obj / MD / ("raid1"+artifact.suffix)).read_bytes(),
                        "REF mismatch " + artifact.name)
            require(sha(ko.read_bytes()) == REF, "installed REF mismatch")
        def read(tool, *args):
            return sp.check_output([cross+tool, *args, "raid1.ko"], cwd=d, text=True)
        info = read("readelf", "-p", ".modinfo")
        imports = sorted(line.split()[-1] for line in read("nm", "-u").splitlines())
        exports = sorted(line.split()[-1] for line in read("nm", "--defined-only").splitlines()
                         if "__ksymtab_" in line)
        if tag == "REF":
            ref_abi = (info, imports, exports)
            result["imports"] = imports
            result["exports"] = exports
            result["modinfo"] = info.strip().splitlines()
        extra = ["__bitmap_equal"] if tag == "BITMAP" else []
        require((info, imports, exports) == (ref_abi[0], sorted(ref_abi[1]+extra), ref_abi[2]), tag+" ABI")
        asm = read("objdump", "-dr")
        (d/"raid1.S").write_text(asm)
        if tag != "REF":
            body = re.search(r"^.*? <raid1_different[^>]*>:\n([\s\S]*?)\n\n", asm, re.M)
            require(body and "memcmp" in body[1], tag+" fallback")
            (d/"predicate.S").write_text(body[0].strip()+"\n")
        build_id = re.search("Build ID: ([0-9a-f]{40})", read("readelf", "-n"))[1]
        sp.run([cross+"objcopy", "--dump-section", ".note.gnu.build-id=note", "raid1.ko", "copy.ko"],
               cwd=d, check=True)
        (d/"copy.ko").unlink()
        result["modules"][tag] = dict(size=ko.stat().st_size, sha256=sha(ko.read_bytes()),
             build_id=build_id, note_sha256=sha((d/"note").read_bytes()), extra=extra,
             object_sha256=sha(o.read_bytes()), source=sha(c.read_bytes()), asm=sha(asm.encode()))
        print(tag, ko.stat().st_size, sha(ko.read_bytes()), build_id)
    require(len({x["build_id"] for x in result["modules"].values()}) == 4, "ambiguous identity")
    (dest/"modules.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["obj", "src", "dest"]:
        parser.add_argument(key, type=lambda s: Path(s).resolve())
    build(**vars(parser.parse_args()))
