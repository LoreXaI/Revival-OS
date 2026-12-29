"""Additional independent synthetic direct writer with the same four profiles."""
import os
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
import launch as l

original = l.orig


def writer(*args):
    image, manifest = original(*args)
    kit = image.parent/"kit"
    binary = l.src/"direct"
    l.check(l.sha(binary) == (l.HERE/"direct.sha256").read_text().split()[0], "direct digest")
    shutil.copy(binary, kit/"direct")
    (kit/"writer.sh").write_text("""sync
echo 1024 > "$md/sync_speed_max"
echo check > "$md/sync_action"
grep -qx check "$md/sync_action"
./direct
grep -qx check "$md/sync_action"
echo idle > "$md/sync_action"
wait_done
echo system > "$md/sync_speed_max"
umount "$data"
mount -o ro,noload "$dev" "$data"
cmp payload "$data/direct"
clean_check check
echo WRITER-PASS
""")
    return image, manifest


if __name__ == "__main__":
    os.umask(0o077)
    lab, l.src, dest = map(lambda x: Path(x).resolve(), sys.argv[1:4])
    work = lab/"lab-results/raid1-opt-01/c"
    p = l.base.inputs(lab,work)
    l.orig = writer
    l.base.setup = l.setup
    l.base.pexpect = SimpleNamespace(spawn=l.exact,EOF=l.base.pexpect.EOF)
    (dest/"direct").mkdir(exist_ok=True)
    for j,(tag,mode,case) in enumerate(l.matrix("writer")):
        d=dest/"direct"/f"{j:02}-{tag}"
        if not (d/"end.json").is_file():
            l.check(not any((x/"STOP").exists() for x in (dest,dest.parent,work,work/"pacing",lab/"lab-results/raid1-opt-02/c")),"reserved")
            name=l.parts(tag)[0]
            p["kernel"]=l.src/name
            l.check(l.sha(p["kernel"])==l.PINS[name],"kernel")
            l.base.boot(p,case,tag,mode,d,work)
        l.validate(d,tag,mode,case)
        l.check((d/"console").read_text().count("DIRECT-8-MiB")==1, "direct")
