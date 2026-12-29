#!/usr/bin/env python3
"""Within-boot alternation on the original guest, no additional kernel probes."""
from pathlib import Path
import os
import subprocess as sp
import sys

from experiment import base,legacy_setup
from control import once

HERE=Path(__file__).parent
SEQUENCE="ABBA"
ORDER=("REF","C4","C4","REF")


def extend(folder,p,tag,mode,case,work):
    image,_=legacy_setup(folder,p,tag,mode,case,work)
    k=folder/"kit"
    prog=k/"guest.sh"
    base.check(base.sha(prog)=="45086baa6caf450746a2f09dc6d75101af7447d0998f082b2dd13a5e917be3bb","guest")
    marker='if test "$mode" = perf;then'
    control=SEQUENCE if mode=="abba" else SEQUENCE.translate(str.maketrans("AB","BA"))
    commands=['echo 200000 > "$md/sync_speed_max"']
    commands.extend(f"./{cmd} mixed > /tmp/sample{i}" for i,cmd in enumerate(control))
    commands.extend(f'echo ITEM-{cmd}; cat /tmp/sample{i}' for i,cmd in enumerate(control))
    prog.write_text(once(prog.read_text(),marker,"\n".join(commands)+"\n"+marker))
    source=base.HERE/"measure.c"
    base.check(base.sha(source)=="71610d4d9ecb4ffffeaa77a840808cfb083a30aa744b93871c8dceb27b30e5a4","source")
    # Same binary and identical body up to this branch. Check overlap at
    # the last delivery for both modes. Unknown intermediate states in B.
    text=once(source.read_text(),"if(!idle())overlap++;",
              "if((argv[0][2]=='A' || i==63) && !idle())overlap++;")
    (folder/"observer.c").write_text(text)
    sp.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror",
            folder/"observer.c","-o",k/"A"],check=True)
    (k/"B").hardlink_to(k/"A")
    manifest={f.name:base.sha(f) for f in sorted(k.iterdir()) if f.name!="checks"}
    (k/"checks").write_text("".join(f"{h}  {name}\n" for name,h in manifest.items()))
    image.unlink()
    sp.run(["mkfs.ext4","-qF","-d",k,image,"16M"],check=True,stdout=sp.DEVNULL)
    return image,manifest


if __name__=="__main__":
    os.umask(0o077)
    lab=Path(sys.argv[1]).resolve()
    work=lab/"lab-results/raid1-opt-01/c"
    out=work/"pacing/observer"
    p=base.inputs(lab,work)
    base.setup=extend
    out.mkdir()
    for i,tag in enumerate(ORDER):
        base.check(not any((d/"STOP").exists() for d in (work,out.parent)),"stop")
        base.boot(p,base.CASES[1],tag,"abba" if i<2 else "baab",out/f"{i:02}-{tag}",work)
