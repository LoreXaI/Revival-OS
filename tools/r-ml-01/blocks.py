"""One-off guests only. Never load these modules on hardware."""
import sys, os, subprocess
from pathlib import Path
from boot import base,orig,sha,T

def setup(folder,p,tag,mode,case,work):
    image,_=orig(folder,p,tag,mode,case,work)
    kit=folder/"kit"
    for src,dst in ((".ko","raid1.ko"),(".note","note")):
        data=tree/(("C4" if spec=="pool" else spec)+src)
        base.check(sha(data)==pins[data.name],"block module")
        (kit/dst).write_bytes(data.read_bytes())
    (kit/"expected").write_text(sha(kit/"raid1.ko")+"  raid1.ko\n")
    guest=kit/"guest.sh"
    script=guest.read_text()
    if spec!="pool" and mode in ("start","return"):
        d=int(spec.split("-")[0])//16
        seq=[(4,0,"check"),(4,0,"mixed"),(4,4261281277,"mixed")]
        if d!=4:
            seq.extend([(d,0,"mixed"),(d,4261281277,"mixed")])
        if mode=="return":
            seq.reverse()
        chunk='''ctl=/sys/module/md_mod/parameters
stats=/sys/module/raid1/parameters/bstats
echo 200000 > "$md/sync_speed_max"
cat /sys/block/sdb/queue/max_sectors_kb /sys/block/sdb/queue/max_segments
'''
        for depth,mask,job in seq:
            chunk+=f'''echo {depth} > "$ctl/depth08"
echo {mask} > "$ctl/mlmask"
echo 0 > "$stats"
echo POINT $(cat "$ctl/depth08") $(cat "$ctl/mlmask")
./measure {job}
echo GATES $(cat "$stats")
echo STATES $(cat "$ctl/mlstate")
echo YIELDS $(cat "$ctl/ny08")
'''
        chunk+='echo 0 > "$ctl/mlmask"\n'
        script=script.replace('if test "$mode" = perf;then',chunk+'if test "$mode" = perf;then')
    if mode=="bitmap":
        script=script.replace("--bitmap=none",'"--bitmap=internal --bitmap-chunk=64"')
        script=script.replace("cat /proc/mdstat",'cat /proc/mdstat; grep -q bitmap /proc/mdstat')
    if mode=="functional":
        target=kit/"functional.sh"
        target.write_text((T/"one.sh").read_text()+"\n"+target.read_text())
    if mode=="boundary":
        script=script.replace('mkfs.ext4 -q', '''size=$(cat /sys/block/md0/size)
test "$size" -gt 131584
echo 130944 > "$md/sync_min"
echo 131584 > "$md/sync_max"
echo 0 > /sys/module/raid1/parameters/bstats
echo check > "$md/sync_action"
for n in $(seq 1 200);do
    set -- $(cat "$md/sync_completed")
    if test "$1" = 131584; then break; fi
    sleep 0.02
done
echo CROSS $(cat /sys/module/raid1/parameters/bstats)
echo max > "$md/sync_max"
wait_done
grep -qx 0 "$md/mismatch_cnt"
echo ENDREGION $(cat /sys/module/raid1/parameters/bstats)
mkfs.ext4 -q''')
    if mode=="badblock":
        script=script.replace('mkfs.ext4 -q', '''bad="$md/dev-sdc3/bad_blocks"
echo '136 8' > "$bad"
echo BBIN $(cat "$bad")
echo 0 > /sys/module/raid1/parameters/bstats
echo check > "$md/sync_action"
wait_done
echo BBCHECK $(cat "$md/mismatch_cnt") $(cat /sys/module/raid1/parameters/bstats)
echo BBOUT $(cat "$bad")
grep -qx '136 8' "$bad"
clean_check check
echo BBAGAIN $(cat "$bad")
# Never try to clear a bad block by changing its sign. This synthetic
# volume has not got a filesystem yet. End its lifetime before the FS test.
test "$parts" = " /dev/sdb3 /dev/sdc3"
test "$dev" = /dev/md0
mdadm --stop "$dev"
for part in $parts; do mdadm --zero-superblock "$part"; done
mdadm --create "$dev" --run --level=1 --metadata=1.0 --raid-devices=2 --bitmap=none $parts
wait_done
test -z "$(cat "$bad")"
mkfs.ext4 -q''')
    if spec=="pool" and mode in ("start","return"):
        seq=[(a,b,c) for a in (0,1,2,3) for b,c in [(0,"check"),(0,"mixed"),(4261281277,"mixed")]]
        if mode=="return":
            seq.reverse()
        chunk='ctl=/sys/module/md_mod/parameters\nctlr=/sys/module/raid1/parameters\necho 200000 > "$md/sync_speed_max"\n'
        for pool,mask,job in seq:
            chunk+=f"""echo {pool} > "$ctlr/labpool"
echo {mask} > "$ctl/mlmask"
echo 0 > "$ctlr/bstats"
echo POINT 4 $(cat "$ctl/mlmask")
echo POOL $(cat "$ctlr/labpool")
./measure {job}
echo GATES $(cat "$ctlr/bstats")
echo STATES $(cat "$ctl/mlstate")
echo YIELDS $(cat "$ctl/ny08")
echo COUNTS $(cat "$ctlr/poolcounts")
"""
        script=guest.read_text().replace('if test "$mode" = perf;then',chunk+'echo 0 > "$ctl/mlmask"\nif test "$mode" = perf;then')
    guest.write_text(script)
    manifest={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {n}\n" for n,h in manifest.items()))
    image.unlink()
    subprocess.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True,stdout=subprocess.DEVNULL)
    return image,manifest

if __name__=="__main__":
    os.umask(0o077)
    lab,tree,out=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    work=lab/"lab-results/raid1-opt-01/c"
    pins={line.split()[1]:line.split()[0] for line in (T/"blocks.sha256").read_text().splitlines()}
    p=base.inputs(lab,work)
    p["kernel"]=tree/"linux/arch/arm/boot/zImage"

    base.setup=setup
    for request in sys.argv[4:]:
        spec,mode=request.split("/")
        if spec=="pool":
            pins={l.split()[1]:l.split()[0] for l in (T/"pool.sha256").read_text().splitlines()}
            pins.update({"pool"+k:pins["C4"+k] for k in (".ko",".note")})
        base.check(sha(p["kernel"])==pins["arch/arm/boot/zImage"],"profile image")
        base.check(mode in ("start","return","functional","fault0","fault1","bitmap","boundary","badblock"),"mode")
        base.check(not any((d/"STOP").exists() for d in (work,work/"pacing",out)),"stop")
        if mode=="boundary":
            import boot
            boot.size=128
            base.FIX["mbr_disk"]=boot.disk
        else:
            from boot import mbr
            base.FIX["mbr_disk"]=mbr
        base.boot(p,base.CASES[1],"C4",mode,out/(spec+"-"+mode),work)
