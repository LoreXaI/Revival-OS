"""Build the guest-only reference or the independent transport control."""
import os
from pathlib import Path
import subprocess as sp
import sys
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sibling as s


def main(base, out, native, profile):
    os.umask(0o077)
    rr = s.HERE.parent/"raid1read/md/RR-LBA.patch"
    a = SimpleNamespace(kind="guest", jobs=2, rr=False, patch=rr)
    s.check(profile in ("original","virtio","virtio-original"), "profile")
    s.check(s.digest(native) == "2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00", "original")
    s.stage(a,base,out)
    obj = out/"obj"
    src = out/"src"
    if profile.endswith("original"):
        dst = src/"drivers/md/raid1.c"
        s.check(not dst.is_symlink() and dst.stat().st_nlink == 1, "private source")
        dst.write_bytes(native.read_bytes())
        s.check(s.digest(dst) == s.digest(native), "source")
    (out/"recipe").write_text(profile+"\n")
    if profile == "original":
        s.build(a,base,out)
        return
    config = obj/".config"
    sp.run([src/"scripts/config","--file",config,"-e","VIRTIO_PCI",
            "-e","VIRTIO_PCI_LEGACY","-e","SCSI_VIRTIO"],check=True)
    cmd = ["make","-s","-C",src,"O="+str(obj),"-j2"]
    sp.run(cmd+["olddefconfig"],check=True)
    s.check("CONFIG_SCSI_VIRTIO=y" in config.read_text().splitlines(), "virtio-scsi")
    sp.run(cmd+["zImage"],check=True)
    print(profile, s.digest(config), s.digest(obj/"arch/arm/boot/zImage"))


if __name__ == "__main__":
    main(*(Path(x).resolve() for x in sys.argv[1:4]),sys.argv[4])
