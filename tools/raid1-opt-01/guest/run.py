#!/usr/bin/env python3
"""Offline ARM926. No TAP, no external block device or host mount."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess as sp
import tempfile

import pexpect

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]
FIX=runpy.run_path(str(BASE/"buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py"))
TAGS=("REF","BITMAP","C4","LDMIA")
M=1024**2
CASES=[("single",1,"-"),("raid1",2,"1.0")]
for level,counts in ((0,"234"),(1,"234"),(10,"4"),(5,"34"),(6,"4")):
    CASES.extend(("raid"+str(level),int(c),"1.2") for c in counts)

def check(test,reason):
    if not test: raise ValueError(reason)

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def write(path,value):
    path.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n")

def inputs(lab,work):
    pin=json.loads((lab/"worktrees/kirkwood-sim/tools/kirkwood-sim/qk01/inputs.json").read_text())
    out={}
    for key in ("dtc","dtb","root_md","system_arm","qemu"):
        p=lab/pin["paths"][key]
        check(p.is_file() and sha(p)==pin["sha256"][key],key)
        out[key]=p
    out["tree"]=work/"build/linux-6.12.119"
    out["kernel"]=out["tree"]/"arch/arm/boot/zImage"
    out["cc"]=lab/"legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-gcc"
    check(sha(out["kernel"])=="c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e","kernel")
    return out

def setup(folder,p,tag,mode,case,work):
    level,n,meta=case
    kit=folder/"kit"
    kit.mkdir()
    for name in ("guest.sh","functional.sh","recover.sh","diag.sh","modprobe.sh","services.sh","fault.sh","writer.sh"):
        if (HERE/name).exists(): shutil.copyfile(HERE/name,kit/name)
    sp.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror",HERE/"measure.c","-o",kit/"measure"],check=True)
    with (kit/"payload").open("xb") as h:
        for i in range(64):
            h.write(bytes((j*31+(j>>8)+i)&255 for j in range(65536))*2)
    (kit/"payload.sha").write_text(sha(kit/"payload")+"  payload\n")
    if level=="raid1":
        modules=work/"modules"
        pins={line.split()[1]:line.split()[0] for line in (HERE/"modules.sha256").read_text().splitlines()}
        for ext,name in ((".ko","raid1.ko"),(".note","note")):
            src=modules/(tag+ext)
            check(sha(src)==pins[src.name],src.name)
            shutil.copyfile(src,kit/name)
        other="C4" if tag=="REF" else "REF"
        for name,key in (("expected",tag),("wrong",other)):
            (kit/name).write_text(pins[key+".ko"]+"  raid1.ko\n")
        raw=(kit/"raid1.ko").read_bytes()
        check(raw.count(b"6.12.119-opt01")==1,"version")
        (kit/"bad.ko").write_bytes(raw.replace(b"6.12.119-opt01",b"6.12.119-wrong"))
    else:
        mods=FIX["modules_for"](level)
        for mod in mods:shutil.copyfile(p["tree"]/mod,kit/Path(mod).name)
        (kit/"modules").write_text(" ".join(Path(x).name for x in mods)+"\n")
    manifest={f.name:sha(f) for f in sorted(kit.iterdir())}
    (kit/"checks").write_text("".join(f"{h}  {name}\n" for name,h in manifest.items()))
    image=folder/"kit.ext4"
    sp.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True,stdout=sp.DEVNULL)
    return image,manifest

def boot(p,case,tag,mode,dest,work):
    dest.mkdir()
    with tempfile.TemporaryDirectory(dir=dest) as scratch:
        tmp=Path(scratch)
        image,pins=setup(tmp,p,tag,mode,case,work)
        import sys
        sys.path.insert(0,str(work.parents[2]/"worktrees/kirkwood-sim/tools/kirkwood-sim/qk01"))
        from guest import seed_dtb
        seed_dtb(p,tmp/"arm.dtb")
        opts=["-M","versatilepb","-cpu","arm926","-m","256","-nographic","-no-reboot",
            "-monitor","none","-audio","none","-nic","none","-kernel",str(p["kernel"]),"-dtb",str(tmp/"arm.dtb"),
            "-append","root=/dev/sda rootwait ro rootflags=noload console=ttyAMA0,115200 init=/bin/sh panic=-1 loglevel=4 opt01.synthetic=1",
            "-drive",f"file={p['root_md']},if=scsi,format=raw,readonly=on","-device","lsi53c895a,id=fixture"]
        for index in range(5):
            disk=tmp/f"member{index}"
            if index==4: disk=image
            else:
                FIX["mbr_disk"](disk,68*M,[(0,0,0),(0,0,0),(0xfd,2048,128*1024)])
            prefix=f"file={disk}"
            if mode in ("fault0","fault1") and index==int(mode[-1]):
                rule=tmp/"blkdebug.conf"
                rule.write_text('[inject-error]\nevent = "none"\nerrno = "5"\niotype = "read"\nsector = "FAULT_SECTOR"\nonce = "on"\nimmediately = "on"\n'.replace("FAULT_SECTOR", "132864" if index else "34816"))
                prefix=f"file=blkdebug:{rule}:{disk}"
            opts+=["-drive",f"id=md{index},{prefix},format=raw,if=none"+(",readonly=on" if index==4 else ""),
                   "-device",f"scsi-hd,bus=fixture.0,drive=md{index},serial=FIXTURE-{index}"]
        write(dest/"start.json",dict(tag=tag,case=case,mode=mode,kit=pins,runner=sha(HERE/"run.py"),
              boot={k:sha(v) for k,v in p.items() if k!="tree"}))
        print(dest.name,flush=True)
        with (dest/"console").open("w") as log:
            g=pexpect.spawn(str(p["qemu"]),opts,encoding="utf-8",codec_errors="replace",timeout=100)
            g.logfile_read=log
            try:
                g.expect(r"# $",timeout=25)
                args=" ".join(map(str,(tag,mode,*case)))
                g.sendline("export PATH=/bin:/sbin:/usr/bin:/usr/sbin; mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /tmp && mount -t tmpfs tmpfs /run && mount -o ro,noload /dev/sdf /mnt && sh -e /mnt/guest.sh "+args)
                g.expect(r"# $")
                g.sendline("sync; umount /mnt; poweroff -f")
                g.expect([r"Power down",r"System halted",pexpect.EOF],timeout=10)
            finally:g.close(force=True)
        text=(dest/"console").read_text()
        check("FINISH rc=0" in text and "VERIFIED "+args in text and ("Power down" in text or "System halted instead" in text),"guest failed")
        check(not re.search("BUG:|WARNING: CPU:|Kernel panic|Oops:|Call trace:",text),"kernel warning")
        write(dest/"end.json",{name:sha(dest/name) for name in ("console","start.json")})

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("lab",type=Path)
    parser.add_argument("name")
    parser.add_argument("mode",choices=("perf","smoke","functional","compat","diag","services","fault0","fault1","writer"))
    parser.add_argument("tags",nargs="*")
    args=parser.parse_args()
    os.umask(0o077)
    lab=args.lab.resolve()
    work=lab/"lab-results/raid1-opt-01/c"
    check(re.fullmatch(r"[a-z0-9-]+",args.name),"name")
    p=inputs(lab,work)
    out=work/args.name
    out.mkdir()
    for tag in args.tags:
        check((tag in TAGS and args.mode!="diag") or (args.mode=="diag" and tag=="DIAG"),"profile")
    series=[(tag,CASES[1]) for tag in args.tags]
    if args.mode=="compat":
        series=([(t,c) for t in args.tags for c in CASES if c[0]=="raid1" and c[1] in (3,4)]
                if args.tags else [("REF",case) for case in CASES])
    check(series,"empty")
    for j,(tag,case) in enumerate(series):
        check(not (work/"STOP").exists(),"PC reserved")
        boot(p,case,tag,args.mode,out/f"{j:02}-{tag}",work)

if __name__=="__main__":main()
