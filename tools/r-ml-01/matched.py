"""Follow-up. Synthetic devices only. Keep the 64 KiB transport and C4."""
import sys,os,subprocess
from pathlib import Path
from boot import base,orig,sha,T,G

R=4261281277
ML=1431655765

def plan(suite,mode):
    if suite=="equal":
        rows=[(32768,pattern,surplus,0,mask)
              for pattern in ("mixed","spread")
              for mask in (0,R,ML) for surplus in (0,2)]
        rows+=[(32768,"check",surplus,0,0) for surplus in (0,2)]
    elif suite=="steady":
        rows=[(16384,"spread",surplus,0,mask)
              for mask in (0,R,ML) for surplus in (0,2)]
        rows+=[(16384,"check",surplus,0,0) for surplus in (0,2)]
    elif suite=="light":
        rows=[(200000,job,s,0,m) for job,m in (("check",0),("mixed",0),("mixed",R)) for s in (0,2)]
    elif suite=="alloc":
        rows=[(200000,pattern,surplus,fol,mask)
              for pattern,mask in (("check",0),("mixed",0),("mixed",R),("mixed",ML))
              for surplus,fol in ((0,0),(2,0),(4,0),(0,1),(2,1),(2,2))]
    else:
        raise ValueError(suite)
    if mode=="return":
        rows.reverse()
    return rows

def setup(folder,p,tag,mode,case,work):
    image,_=orig(folder,p,tag,mode,case,work)
    kit=folder/"kit"
    for src,dst in ((".ko","raid1.ko"),(".note","note")):
        data=tree/("C4"+src)
        base.check(sha(data)==pins[data.name],"module")
        (kit/dst).write_bytes(data.read_bytes())
    (kit/"expected").write_text(sha(kit/"raid1.ko")+"  raid1.ko\n")
    prog=folder/"measure.c"
    code=(G/"measure.c").read_text().replace('int mixed=!strcmp(argv[1],"mixed");',
        'int spread=!strcmp(argv[1],"spread"); int mixed=spread || !strcmp(argv[1],"mixed");')
    code=code.replace("OK(read(input",'''if(spread && i && i%8==0){
                number at=start+(i/8)*125000000ULL, stamp=now();
                if(at>stamp)OK(!usleep((at-stamp)/1000));
            }
            number from=now();
            OK(read(input''').replace("chunks[i]=t-last;","chunks[i]=t-from;")
    if suite=="steady":
        code=code.replace("125000000ULL","375000000ULL")
    prog.write_text(code)
    subprocess.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror",prog,"-o",kit/"measure"],check=True)
    guest=kit/"guest.sh"
    script=guest.read_text()
    chunk='ctl=/sys/module/md_mod/parameters\nctlr=/sys/module/raid1/parameters\n'
    for rate,job,pool,folio,mask in plan(suite,mode):
        chunk+=f'''echo {rate} > "$md/sync_speed_max"
echo {pool} > "$ctlr/labpool"
echo {folio} > "$ctlr/folmode"
echo {mask} > "$ctl/mlmask"
echo 0 > "$ctlr/bstats"
echo POINT 4 $(cat "$ctl/mlmask")
echo PLAN {rate} {job} $(cat "$ctlr/labpool") $(cat "$ctlr/folmode")
./measure {job}
echo GATES $(cat "$ctlr/bstats")
echo STATES $(cat "$ctl/mlstate")
echo YIELDS $(cat "$ctl/ny08")
echo COUNTS $(cat "$ctlr/poolcounts")
'''
    guest.write_text(script.replace('if test "$mode" = perf;then',chunk+'''echo 0 > "$ctl/mlmask"
echo 0 > "$ctlr/labpool"
echo 0 > "$ctlr/folmode"
echo 200000 > "$md/sync_speed_max"
if test "$mode" = perf;then'''))
    manifest={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {n}\n" for n,h in manifest.items()))
    image.unlink()
    subprocess.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True,stdout=subprocess.DEVNULL)
    return image,manifest

if __name__=="__main__":
    os.umask(0o077)
    lab,tree,out=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    work=lab/"lab-results/raid1-opt-01/c"
    light={request.startswith("light/") for request in sys.argv[4:]}
    base.check(len(light)==1,"one probe per boot series")
    tag="light" if True in light else "folio"
    pins={l.split()[1]:l.split()[0] for l in (T/(tag+".sha256")).read_text().splitlines()}
    p=base.inputs(lab,work)
    p["kernel"]=tree/"linux/arch/arm/boot/zImage"
    base.check(sha(p["kernel"])==pins["arch/arm/boot/zImage"],"image")
    base.setup=setup
    for request in sys.argv[4:]:
        suite,mode=request.split("/")
        base.check(mode in ("start","return"),"mode")
        base.check(not any((d/"STOP").exists() for d in (work,work/"pacing",out)),"stop")
        base.boot(p,base.CASES[1],"C4",mode,out/(suite+"-"+mode),work)
