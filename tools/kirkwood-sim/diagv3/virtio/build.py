"""Build the combined guest only. Never edit a deployed module or base tree."""
from pathlib import Path
from types import SimpleNamespace
import subprocess as sp
import sys
import os
import json

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import sibling as s

def build(base,root,observer):
    os.umask(0o077)
    base=base.absolute()  # Kbuild records the lexical path even after archival.
    s.check(not root.exists() and root.is_absolute(),"new absolute directory")
    args=SimpleNamespace(kind="guest",patch=HERE/"ra/ra.patch",rr=True)
    s.stage(args,base,root)
    src, obj = root/"src",root/"obj"
    file=src/"drivers/md/raid1.c"
    s.check(not file.is_symlink() and file.stat().st_nlink==1 and
            s.digest(file)=="bd6052a0c627fc7e290baddbfcca8cac64d2e9bc4a7ad6e972d994b88048710a","RR")
    if observer:
        source=file.read_text()
        anchor="\tdisk = unlikely(kb && !retry) ? raid1_region_disk(conf, r1_bio, kb) : -1;\n"
        s.check(source.count(anchor)==1,"selector")
        source=source.replace(anchor,anchor+'''
	if (r1_bio->sectors == 8 && (r1_bio->sector == 32768 ||
				    r1_bio->sector == 130816))
		pr_info("RRPROBE lba=%llu kb=%u retry=%d rr=%d degraded=%d recovery=%d\\n",
			(unsigned long long)r1_bio->sector, kb, retry, disk,
			READ_ONCE(conf->mddev->degraded), !!READ_ONCE(conf->mddev->recovery));
''')
        file.write_text(source)
    config=obj/".config"
    sp.run([src/"scripts/config","--file",config,"-e","VIRTIO_PCI",
            "-e","VIRTIO_PCI_LEGACY","-e","SCSI_VIRTIO"],check=True)
    cmd=["make","-s","-C",src,"O="+str(obj),"-j2"]
    sp.run(cmd+["olddefconfig"],check=True)
    s.check(s.digest(config)=="b175c4f0e830bfe350fb0fac3115cc7fc7cb715912529d20807cd982645c24e7","virtio config")
    sp.run(cmd+["zImage"],check=True)
    record=dict(observer=observer,config=s.digest(config),raid1=s.digest(file),
                ra=s.digest(src/"mm/readahead.c"),vmlinux=s.digest(obj/"vmlinux"),
                kernel=s.digest(obj/"arch/arm/boot/zImage"))
    (root/"build.json").write_text(json.dumps(record,indent=2,sort_keys=True)+"\n")

if __name__=="__main__":
    if sys.argv[3] not in ("trace","plain"):
        raise ValueError("observer")
    build(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]=="trace")
