"""Derive isolated storage checks from the CRC-pinned synthetic RCA harness."""
from pathlib import Path
import sys
import os

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/"rca"))
import case
import spare

def sub(s,old,new):
    if s.count(old)!=1:
        raise ValueError(old)
    return s.replace(old,new)

def generate(dest,side,access,extra=False):
    if side not in (0,1) or access not in ("ro","rw"):
        raise ValueError("case")
    os.umask(0o077)
    if extra:
        spare.prepare(dest,"virtio","rr-on","trace")
    else:
        case.create(dest,"rr-on","virtio","fault")
    p=dest/"retry.py"
    text=p.read_text()
    text=sub(text,"for n in [0]:",f"for n in [{side}]:")
    marker="    (kit/'fault.sh').write_bytes"
    text=sub(text,marker,'''    b.check(g.read_text().count("step=1")==1, "rotation")
    g.write_text(g.read_text().replace('step=1', ROT+'step=1'))
'''+marker)
    text="ROT="+repr((here/"rotation.sh").read_text())+"\n"+text
    if extra:
        text=sub(text,'errno = "122"','errno = "5"')
        text=sub(text,'iotype = "write"\\nsector = "34816"\\nonce = "on"', 'iotype = "write"\\nsector = "34816"\\nonce = "off"')
    p.write_text(text)
    q=dest/"retry.sh"
    s=q.read_text()
    s=sub(s,'dmesg |tail -22','echo READ-DONE; dmesg |grep -F "Result: hostbyte="')
    s=sub(s,'grep -qx 0 "$sel"\necho 2','grep -qx 0 "$sel"\n'+
          'echo CASE '+access+' '+str(side)+' '+str(int(extra))+'\n'+
          'for f in /sys/block/sdd/device/scsi_disk/*/max_retries; do echo 0 > "$f"; grep -qx 0 "$f"; done\necho 2')
    s=sub(s,'echo RETRY-BEGIN','sleep 0.3\necho RETRY-BEGIN')
    if access=="rw":
        s=sub(s,'mdadm --readonly "$dev"\ngrep -qx readonly "$md/array_state"', 'grep -qE "^(clean|active)$" "$md/array_state"')
        s=sub(s,'to other mirror: ${peer}3','to other mirror: ')
        s=sub(s,'mdadm --readwrite "$dev"', 'echo RW-RETRY')
    s=sub(s,'echo RECOVER-READ','grep -qx recover "$md/sync_action"\necho RECOVER-READ')
    if extra:
        s=sub(s,'echo system > "$md/sync_speed_max"',(here/"spare.sh").read_text())
    s=sub(s,'clean_check check\nparts=', '''dmesg | grep 'RRPROBE' || :
clean_check check
echo SYNC "$(cat "$md/degraded")" "$(cat "$md/mismatch_cnt")"
for letter in "$peer" sdd; do
    echo 3 > /proc/sys/vm/drop_caches
    echo MEMBER "$letter" "$(dd if=/dev/${letter}3 bs=65536 count=1023 | sha256sum)"
done
parts=''')
    if extra:
        s=sub(s,'"$peer" sdd;', '"$peer" sde;')
        s=sub(s,'/dev/sdd3"\necho RR-RETURN','/dev/sde3"\necho RR-RETURN')
    q.write_text(s)

if __name__=="__main__":
    generate(Path(sys.argv[1]),int(sys.argv[2]),sys.argv[3],bool(int(sys.argv[4])))
