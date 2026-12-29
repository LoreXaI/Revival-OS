#!/usr/bin/env python3
"""Extend the pinned guest in temporary space. Never write into historical stages."""
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import run as base
from run import sha, check

legacy_setup=base.setup
shared="/tmp/data/payload"


def standard(mode):
    idle=("off",200000,1,0,shared)
    f=("native",200000)
    n=("native",16384)
    g=("carry",19968)
    high=("carry",79872)
    def cases(pair,delay=0,path=shared):
        return [(*pair,p,delay,path) for p in (0,1)]
    if mode=="pilot":
        return [idle,*cases(f),(*g,1,0,shared)]
    plan=[idle,*cases(f),*cases(n),*cases(g),*cases(high),
          (*f,1,80000,shared),(*f,1,0,"/tmp/ram"),(*f,1,0,"/dev/sdd3")]
    if mode=="reverse":
        return list(reversed(plan))
    check(mode=="forward","mode")
    return plan


def thresholds(mode):
    rows=[(policy,limit,probe,0,shared,depth)
          for depth in (4,2,1,8)
          for policy,limit,probe in (("native",200000,0),("native",200000,1),
                                     ("carry",79872,1))]
    return rows if mode=="ascending" else rows[::-1]


def design(mode):
    if mode in ("ascending","descending"):
        return thresholds(mode)
    return [(*r,4) for r in standard(mode)]


def kit(folder,p,tag,mode,case,work):
    image,_=legacy_setup(folder,p,tag,mode,case,work)
    kit=folder/"kit"
    program=kit/"guest.sh"
    check(sha(program)=="45086baa6caf450746a2f09dc6d75101af7447d0998f082b2dd13a5e917be3bb","shell")
    key='if test "$mode" = perf;then'
    text=program.read_text()
    check(text.count(key)==1,"anchor")
    program.write_text(text.replace(key,'. /mnt/phases.sh\n'+key))
    shutil.copyfile(HERE/"phases.sh",kit/"phases.sh")
    (kit/"phases").write_text("".join(" ".join(map(str,row))+"\n" for row in design(mode)))
    sp.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror",HERE/"timeline.c",
            "-o",kit/"timeline"],check=True)
    manifest={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {name}\n" for name,h in manifest.items()))
    image.unlink()
    sp.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True,stdout=sp.DEVNULL)
    return image,manifest


def main():
    lab,tmp,name,mode,*tags=sys.argv[1:]
    lab=Path(lab).resolve()
    work=lab/"lab-results/raid1-opt-01/c"
    out=work/"pacing"
    check(name.isalnum() and tags and all(t in base.TAGS for t in tags),"selection")
    os.umask(0o077)
    p=base.inputs(lab,work)
    check(sha(HERE.parent/"measure.c")=="71610d4d9ecb4ffffeaa77a840808cfb083a30aa744b93871c8dceb27b30e5a4","reader")
    check(sha(HERE.parent/"run.py")=="6a76c359d0218293a89ac3c816d4a86f23781278d0f2f0c479bc3323f025280f","runner")
    p["kernel"]=Path(tmp)/"linux/arch/arm/boot/zImage"
    check(sha(p["kernel"])=="dd3137a16fbc7e9495ac08db75ed964e6057ff5e9f70579fd1f99e4df039ac05","kernel")
    base.setup=kit
    (out/name).mkdir()
    for i,tag in enumerate(tags):
        check(not any((d/"STOP").exists() for d in (work,out)),"STOP")
        base.boot(p,base.CASES[1],tag,mode,out/name/f"{i:02}-{tag}",work)


if __name__=="__main__":
    main()
