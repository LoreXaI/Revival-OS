#!/usr/bin/env python3
"""Separate instrumented pair. The six main boots continue to use original modules."""
from pathlib import Path
import sys
import subprocess as sp
import shutil

from experiment import base, kit

PLAN=[("off",200000,1),("native",200000,1),("native",16384,1),("carry",19968,1)]


def extra(folder,p,tag,mode,case,work):
    image,_=kit(folder,p,tag,"pilot",case,work)
    source=work/"pacing/probes"
    pins={s.split()[1]:s.split()[0] for s in (Path(__file__).with_name("probes.sha256")).read_text().splitlines()}
    k=folder/"kit"
    for src,dst in ((tag+".ko","raid1.ko"),(tag+".note","note")):
        base.check(base.sha(source/src)==pins[src],"probe module")
        shutil.copyfile(source/src,k/dst)
    (k/"expected").write_text(pins[tag+".ko"]+"  raid1.ko\n")
    (k/"phases").write_text("".join(f"{mode} {limit} {sample} 0 /tmp/data/payload 4\n" for mode,limit,sample in PLAN))
    sh=k/"phases.sh"
    script=sh.read_text().replace("    ./timeline", """    cat /sys/module/raid1/parameters/watch08
    ./timeline""").replace("    echo N > \"$ctl/probe08\"", """    cat /sys/module/raid1/parameters/watch08
    echo N > "$ctl/probe08" """)
    base.check(script.count("/watch08")==2,"markers")
    sh.write_text(script+"\n. /mnt/consumers.sh\n")
    here=Path(__file__).parent
    shutil.copyfile(here/"consumers.sh",k/"consumers.sh")
    sp.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror",here/"dual.c",
            "-o",k/"dual"],check=True)
    manifest={f.name:base.sha(f) for f in sorted(k.iterdir()) if f.name!="checks"}
    (k/"checks").write_text("".join(f"{h}  {name}\n" for name,h in manifest.items()))
    image.unlink()
    sp.run(["mkfs.ext4","-qF","-d",k,image,"16M"],check=True,stdout=sp.DEVNULL)
    return image,manifest


if __name__=="__main__":
    import experiment
    base.setup=extra
    experiment.kit=extra
    experiment.main()
