"""Integrity controls on guest loopback. Fresh boot and array per profile."""
import os
from pathlib import Path
import subprocess
import sys
from panel import boot, replace, PINS, PROFILES

SERVICES = ("C4-A","LDMIA-D","LDMIA-A","C4-D")


def script(profile):
    pool,mask = PROFILES[profile]
    body = (boot.G/"services.sh").read_text()
    body = replace(body, "[fixture]", """[memory]
path = /tmp/memory
valid users = revival
read only = yes
[fixture]""")
    body = replace(body, "    echo 4096", "    echo 8192")
    body = replace(body, "    echo check", "    echo 0 > $p/bstats\n    echo check")
    body = body.replace('    cat "$md/sync_completed"', '''    echo PROGRESS $(cat "$md/sync_completed")
    echo VOLUME $(cat /sys/block/md0/stat)''')
    body = replace(body, "    echo \"DELIVERY", """    echo COUNTS $pool $(cat "$p/poolcounts")
    echo STATES $(cat "$ctl/mlstate")
    echo YIELDS $(cat "$ctl/ny08")
    echo "DELIVERY""")
    command, = (l for l in body.splitlines() if l.startswith("smbclient "))
    body = replace(body, command, command.replace("/fixture ", "/memory ")+
                   "\nfinish_read RAM311\nstart_read\n"+command)
    return f"""p=/sys/module/raid1/parameters
ctl=/sys/module/md_mod/parameters
pool={pool}
echo $pool > $p/labpool
echo 0 > $p/folmode
echo 4 > $ctl/depth08
echo {mask} > $ctl/mlmask
grep -qx $pool $p/labpool
grep -qx 0 $p/folmode
grep -qx 4 $ctl/depth08
grep -qx {mask} $ctl/mlmask
mkdir /tmp/memory
cp payload /tmp/memory/payload
chmod 755 /tmp/memory
chmod 644 /tmp/memory/payload
umount "$data"
mount -o ro,noload "$dev" "$data"
echo SIZE $(cat /sys/block/md0/size)
""" + body + """
echo 0 > $p/labpool
echo 0 > $ctl/mlmask
"""


def setup(folder, p, tag, mode, case, work):
    image,_ = boot.orig(folder,p,tag,mode,case,work)
    kit = folder/"kit"
    for src,dst in ((".ko","raid1.ko"),(".note","note")):
        (kit/dst).write_bytes((tree/(tag+src)).read_bytes())
    (kit/"expected").write_text(PINS[tag+".ko"]+"  raid1.ko\n")
    raw = (kit/"raid1.ko").read_bytes()
    boot.base.check(raw.count(b"6.12.119-opt01")==1,"ABI")
    (kit/"bad.ko").write_bytes(raw.replace(b"6.12.119-opt01",b"6.12.119-wrong"))
    (kit/"services.sh").write_text(script(profile))
    pins = {f.name:boot.sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {n}\n" for n,h in pins.items()))
    image.unlink()
    subprocess.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True)
    return image,pins


if __name__=="__main__":
    os.umask(0o077)
    lab,tree,out = map(lambda x:Path(x).resolve(),sys.argv[1:4])
    work = lab/"lab-results/raid1-opt-01/c"
    p = boot.base.inputs(lab,work)
    p["kernel"] = tree/"linux/arch/arm/boot/zImage"
    boot.base.setup = setup
    for name in sys.argv[4:]:
        boot.base.check(name in SERVICES,"profile")
        tag,profile = name.split("-")
        for key in ["arch/arm/boot/zImage",tag+".ko",tag+".note"]:
            path = p["kernel"] if "/" in key else tree/key
            boot.base.check(boot.sha(path)==PINS[key],key)
        boot.base.check(not any((d/"STOP").exists() for d in
                        (work,work/"pacing",out,out.parent)),"stop")
        boot.base.boot(p,boot.base.CASES[1],tag,"services",out/name,work)
