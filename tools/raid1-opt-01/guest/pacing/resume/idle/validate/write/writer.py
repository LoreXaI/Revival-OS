import sys,os
from pathlib import Path
sys.path.insert(0,os.environ.get("IDLE",str(Path(__file__).resolve().parents[2])))
from trial import HERE,launch
import subprocess as sp
import series
sha=launch.sha

def setup(folder,p,tag,mode,case,work):
    image,_=launch.kit(folder,p,tag,"pilot",case,work)
    k=folder/"kit"
    rows=[(post,n) for post in (0,4,19) for n in (2,3,5,6,7)]
    if mode=="return": rows.reverse()
    (k/"phases").write_text("".join(f"{post} {n}\n" for post,n in rows))
    (k/"phases.sh").write_text('''ctl=/sys/module/md_mod/parameters
echo 200000 > "$md/sync_speed_max"
echo 4 > "$ctl/depth08"
echo N > "$ctl/gate08"
echo N > "$ctl/probe08"
cat /sys/block/sdb/queue/scheduler
umount "$data"
mount -o noatime "$dev" "$data"
dd if=/dev/zero of="$data/sink" bs=128K count=64 conv=fsync
sync
while read -r post kind; do
    echo "$post" > "$ctl/pass08"
    grep -qx "$post" "$ctl/pass08"
    echo "CELL $post $kind"
    if test "$kind" = 0; then ./measure check; else ./mix "$kind"; fi
    echo COUNT $(cat "$ctl/nd08" "$ctl/ny08" "$ctl/nr08" "$ctl/nw08")
    if test "$kind" != 2; then cmp payload "$data/sink"; fi
done < phases
echo 15 > "$ctl/pass08"
. /mnt/writer.sh
echo 0 > "$ctl/pass08"
echo MIXPASS
''')
    sp.run([p["cc"],"-I",HERE.parents[2],"-O2","-static","-Wall","-Wextra","-Werror",Path(__file__).with_name("writer.c"),"-o",k/"mix"],check=True)
    manifest={f.name:sha(f) for f in sorted(k.iterdir()) if f.name!="checks"}
    (k/"checks").write_text("".join(f"{h}  {name}\n" for name,h in manifest.items()))
    image.unlink()
    sp.run(["mkfs.ext4","-qF","-d",k,image,"16M"],check=True,stdout=sp.DEVNULL)
    return image,manifest

if __name__=="__main__":
    launch.setup=setup
    launch.run(Path(sys.argv[1]),Path(sys.argv[2]),"writers",Path(__file__).with_name("filter.sha256").read_text().splitlines()[-1].split()[0],("C4",))
