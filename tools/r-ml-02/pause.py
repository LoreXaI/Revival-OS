"""Post-selection replication and two short diagnostic windows at different MD phases."""
from pathlib import Path
import os,sys,subprocess
import transfer as tr
from transfer import check,sha,base,T,PINS

def setup(folder,p,tag,mode,case,work):
    tr.panel="gate"
    image,manifest=tr.setup(folder,p,tag,mode,case,work)
    if panel in ("headroom","verify","again","small","peer","confirm"):
        return image,manifest
    kit=folder/"kit"
    src=(T/"exposure.c").read_text().replace("?64:1024","?64:256").replace(
        "OK(n!=1024","OK(n!=256").replace("125000","1000000")
    src=src.replace("start=now();","start=now(),returned[256];").replace(
        "        for(unsigned j","        returned[i]=now()-from;\n        for(unsigned j")
    src=src.replace('    OK(!strcmp(get(DIR "last_',r'''    for(unsigned i=0;i<n;i++){
        if(i%32==0)printf("RET %u",i);
        printf(" %llu",returned[i]);
        if(i%32==31)puts("");
    }
    OK(!strcmp(get(DIR "last_''')
    (folder/"focus.c").write_text(src)
    subprocess.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror","-I",folder,
                    folder/"focus.c","-o",kit/"timeline"],check=True)
    (kit/"measure").unlink()
    f=kit/"guest.sh"
    h=f.read_text()
    a='echo 16384 > "$md/sync_speed_max"'
    tail='echo 0 > "$ctl/mlmask"\necho 0 > "$ctlr/labpool"'
    head,rest=h.split(tail,1)
    first,*cases=head.split(a)
    check(len(cases)==4,"sequence")
    new=first+'echo Y > "$ctl/probe08"\ngrep -qx Y "$ctl/probe08"\n'
    for s in cases:
        if 'echo POINT B ' not in s and 'echo POINT D ' not in s: continue
        if panel in ("native","shift"):
            s=s.replace('echo Y > "$ctl/gate08"','echo N > "$ctl/gate08"').replace(
                'grep -qx Y','grep -qx N').replace("long","late")
        new+=a+s.replace("./measure ","./timeline ").replace('echo YIELDS','cat /proc/opt08\necho YIELDS')
    f.write_text(new+'echo N > "$ctl/probe08"\n'+tail+rest)
    manifest={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {n}\n" for n,h in manifest.items()))
    image.unlink()
    subprocess.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True,stdout=subprocess.DEVNULL)
    return image,manifest

if __name__=="__main__":
    os.umask(0o077)
    lab,tr.tree,out=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    work=lab/"lab-results/raid1-opt-01/c"
    p=base.inputs(lab,work)
    p["kernel"]=tr.tree/"linux/arch/arm/boot/zImage"
    pins=(T/"small.sha256").read_text().splitlines()[-1].split()[0]
    base.setup=setup
    for panel in sys.argv[4:]:
        check(panel in ("headroom","verify","bounded","confirm","peer","again","pace","native","small","compact","work","shift","dispatch"),"panel")
        instrumented=panel in ("work","shift","dispatch")
        if instrumented:
            PINS.update({f:h for h,f in (s.split() for s in (T/("dispatch.sha256" if panel=="dispatch" else "worker.sha256")).read_text().splitlines())})
        expected=pins if panel in ("small","compact","peer","confirm") else PINS["arch/arm/boot/zImage"]
        if panel in ("headroom","verify","bounded"):
            expected=(T/"headroom.sha256").read_text().splitlines()[-1].split()[0]
        check(sha(p["kernel"])==expected,"image")
        sequence=[("LDMIA","start"),("LDMIA","return")]
        if panel=="peer": sequence=[("C4","start"),("C4","return")]
        if instrumented or panel=="headroom": sequence=[("C4","start")]+sequence+[("C4","return")]
        for tag,mode in sequence:
            check(not any((d/"STOP").exists() for d in (work,work/"pacing",out)),"stop")
            base.boot(p,base.CASES[1],tag,mode,out/f"{panel}-{tag}-{mode}",work)
