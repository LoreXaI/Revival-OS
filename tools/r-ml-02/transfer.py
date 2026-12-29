"""Run one panel per boot, using the existing disposable RAID1 guest."""
import os,subprocess,sys
from pathlib import Path
T=Path(__file__).resolve().parent
sys.path.insert(0,str(T.parent/"r-ml-01"))
from boot import base,sha,orig,G
from score import check
from learn import R
ML=0x55555555
PINS={k:h for h,k in (l.split() for l in (T/"transfer.sha256").read_text().splitlines())}

def plan(panel,tag,order):
    check(tag in ("C4","LDMIA") and order in ("start","return"),"request")
    check(panel in ("main","phase","repeat","gate","trace"),"panel")
    rows=[]
    def add(limit,job,cases):
        for case in cases:
            mask=R if case in "BD" else ML if case in "EF" else 0
            rows.append((case,limit,job,2 if case in "CDF" else 0,mask))
    if panel in ("gate","trace"):
        if panel=="gate":
            add(16384,"long","ABCD")
        else:
            add(200000,"short","BD")
        return rows if order=="start" else rows[::-1]
    if panel=="main":
        add(200000,"solo","AC")
    if panel!="repeat":
        add(200000,"short","ABCD")
    if panel=="main":
        add(16384,"solo","AC")
        add(16384,"spread","ABCD")
    add(16384,"late" if panel=="phase" else "long",
        "ABCDEF" if panel=="main" and tag=="LDMIA" else "ABCD")
    return rows if order=="start" else rows[::-1]

def setup(folder,p,tag,mode,case,work):
    image,_=orig(folder,p,tag,mode,case,work)
    kit=folder/"kit"
    for src,dst in ((".ko","raid1.ko"),(".note","note")):
        data=tree/(tag+src)
        check(sha(data)==PINS[data.name],"module")
        (kit/dst).write_bytes(data.read_bytes())
    (kit/"expected").write_text(sha(kit/"raid1.ko")+"  raid1.ko\n")
    (folder/"measure.c").write_text((G/"measure.c").read_text().split("int main(")[0])
    subprocess.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror","-I",folder,
                    T/"exposure.c","-o",kit/"measure"],check=True)
    guest=kit/"guest.sh"
    chunk='ctl=/sys/module/md_mod/parameters\nctlr=/sys/module/raid1/parameters\n'
    for label,limit,job,pool,mask in plan(panel,tag,mode):
        chunk+=f'''echo {limit} > "$md/sync_speed_max"
echo {pool} > "$ctlr/labpool"
echo 0 > "$ctlr/folmode"
echo {mask} > "$ctl/mlmask"
echo 0 > "$ctlr/bstats"
echo POINT {label} $(cat "$md/sync_speed_max") {job} $(cat "$ctlr/labpool") $(cat "$ctl/mlmask") $(cat "$ctl/depth08")
./measure {job}
echo GATES $(cat "$ctlr/bstats")
echo STATES $(cat "$ctl/mlstate")
echo YIELDS $(cat "$ctl/ny08")
echo COUNTS $(cat "$ctlr/poolcounts")
'''
    chunk+='echo 0 > "$ctl/mlmask"\necho 0 > "$ctlr/labpool"\necho 200000 > "$md/sync_speed_max"\n'
    entry='if test "$mode" = perf;then'
    check(guest.read_text().count(entry)==1,"entry")
    guest.write_text(guest.read_text().replace(entry,chunk+entry))
    if panel in ("gate","trace"):
        flag="gate08" if panel=="gate" else "probe08"
        code=guest.read_text().replace('echo 0 > "$ctlr/bstats"',
            f'echo Y > "$ctl/{flag}"\ngrep -qx Y "$ctl/{flag}"\necho 0 > "$ctlr/bstats"')
        if panel=="trace":
            (kit/"measure").rename(kit/"timeline")
            code=code.replace("./measure short","./timeline short").replace(
                'echo YIELDS', 'cat /proc/opt08\necho YIELDS')
        guest.write_text(code.replace(entry,f'echo N > "$ctl/{flag}"\n'+entry))
    manifest={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {n}\n" for n,h in manifest.items()))
    image.unlink()
    subprocess.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True,stdout=subprocess.DEVNULL)
    return image,manifest

if __name__=="__main__":
    os.umask(0o077)
    lab,tree,out=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    work=lab/"lab-results/raid1-opt-01/c"
    p=base.inputs(lab,work)
    p["kernel"]=tree/"linux/arch/arm/boot/zImage"
    check(sha(p["kernel"])==PINS["arch/arm/boot/zImage"],"image")
    base.setup=setup
    for panel in sys.argv[4:]:
        for tag,mode in [("C4","start"),("LDMIA","start"),("LDMIA","return"),("C4","return")]:
            if panel=="trace" and mode=="return": continue
            check(not any((d/"STOP").exists() for d in (work,work/"pacing",out)),"stop")
            base.boot(p,base.CASES[1],tag,mode,out/f"{panel}-{tag}-{mode}",work)
