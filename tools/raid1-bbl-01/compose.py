"""Only create new, unsigned local files from the exact OPT03 image. No mount."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import tempfile

from g13 import require, sha

INPUT = "15f48fd49a89dfb23cb63842d48baa8e7992582166728f0e5dec9fc5e81bdbfa"
MANIFEST = "20c09fba58599417447ed27c8d1948bb3f7554bfd25307efcab7a939695fa832"
H3 = {
    "kit/pair-forward/revival-direct.uImage": "6f23c4f91ce9e44790cc3d2f8df6906eb9bcb3928587a40f28e1a9118e3a3b2a",
    "kit/pair-forward/RootFS1-stock.bin": "217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b",
    "dtb-a/H3-01B.dtb": "5864b79f62f17c212a2459d99eed70e85aee853463e56a6f064c7c7d67e96c9a",
    "a/obj/vmlinux": "e6413c73265e1d2c8719741c57081f0b6b369c203876f77c73c8f7d80db7286d",
}
FILES = sorted("/usr/"+prefix+"/"+name for prefix,names in {
    "share/revival-observer/public": "observer.js view-storage-recovery.js view-layout.js",
    "lib/revival": "storage-alert-cache.sh",
    "libexec": "revival-telemetry",
    "libexec/revival": "storage-event storage-raid-replace storage-raid-boot storage-raid-common.sh storage-volumes storage-layout-managed storage-layout storage-protection health-compat.sh",
    "sbin": "revival-storage-maintenance revival-raid-read-write revival-storage-health revival-storage-health-c",
}.items() for name in names.split())


def debug(image, cmd):
    p = sp.run(["debugfs","-R",cmd,image],check=True,capture_output=True)
    require(len(p.stderr.splitlines()) == 1, cmd)
    return p.stdout


def attributes(image,name):
    text = debug(image,"stat "+name).decode()
    for pat in [r"Type: regular",r"User: +0 +Group: +0",r"Links: 1 ",r"File ACL: 0\n"]:
        require(re.search(pat,text), name)
    return re.search("Mode: +(0[0-7]{3})", text)[1]


def verify_tree(image):
    # Compare every file, symlink, folder and device exposed via a read-only dump.
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)/"tree"
        root.mkdir()
        p = sp.run(["debugfs","-R","rdump / tree", image],cwd=td,check=True,capture_output=True)
        for msg in p.stderr.splitlines()[1:]:
            require(b"while changing ownership" in msg,msg)
        return {"/"+str(f.relative_to(root)): os.readlink(f) if f.is_symlink() else
                sha(f) if f.is_file() else "dir" for f in root.rglob("*")}


def compose(base,h3,ref,new,out):
    info = base/"p1.json"
    src = base/"candidate.ext4"
    require(sha(info)==MANIFEST and sha(src)==INPUT, "input")
    for path,pin in H3.items():
        require(sha(h3/path)==pin,path)
    old = json.loads(info.read_text())
    require(old["p1"]==INPUT and len(old["changed_files"])==4 and
            set(old["changed_files"]).isdisjoint(FILES), "OPT03")
    before = verify_tree(src)
    for k,v in old["files"].items():
        require(before.get(k)==v,k)
    def stage(p):
        return {"/"+str(f.relative_to(p)):sha(f) for f in p.rglob("*") if f.is_file()}
    orig, now = stage(ref), stage(new)
    require(orig.keys()==now.keys(), "staging inventory")
    delta = {k:v for k,v in now.items() if orig[k]!=v}
    require(sorted(delta)==FILES,sorted(set(delta)^set(FILES)))
    out.mkdir(mode=0o700)
    image = out/"candidate.ext4"
    data = src.read_bytes()
    stamp = str(struct.unpack_from("<I",data,1024+48)[0])
    with image.open("xb") as f:
        f.write(data)
    batch = []
    for k in FILES:
        require(before[k]==orig[k],k)
        mode = attributes(src,k)
        batch += ["rm "+k,"write ."+k+" "+k,"sif "+k+" mode 010"+mode]
        for field in ("atime","ctime","mtime","crtime"):
            batch += [f"sif {k} {field} @{stamp}",f"sif {k} {field}_extra 0"]
    p = sp.run(["debugfs","-w","-f","-",image], cwd=new,input="\n".join(batch)+"\n",
               text=True,capture_output=True,check=True,env=dict(os.environ,E2FSPROGS_FAKE_TIME=stamp,TZ="UTC",LC_ALL="C"))
    require(len(p.stderr.splitlines())==1,p.stderr)
    sp.run(["e2fsck","-fn",image],check=True,stdout=sp.DEVNULL)
    after = verify_tree(image)
    require(after==before|delta,"unexpected tree delta")
    for k in FILES:
        require(attributes(src,k)==attributes(image,k),k)
    post = image.read_bytes()
    require(len(post)==len(data)==128<<20,"length")
    blocks = [i for i in range(0,len(data),4096) if data[i:i+4096]!=post[i:i+4096]]
    restore = bytearray(post)
    for i in blocks:
        restore[i:i+4096] = data[i:i+4096]
    require(hashlib.sha256(restore).hexdigest()==INPUT and sha(src)==INPUT,"return")
    report = dict(variant="RAID1-BBL-01",p1=sha(image),source=INPUT,rollback=INPUT,
                  kernel=old["kernel"],fdt=old["fdt"],modules=old["modules"],h3=H3,
                  files=old["files"]|delta,changed_files=FILES,changed_blocks=len(blocks),
                  source_files={k:orig[k] for k in FILES}, entries=len(before), signed_for_device=False)
    (out/"p1.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(report["p1"],len(blocks),len(before))


if __name__=="__main__":
    os.umask(0o077)
    compose(*(Path(a).resolve() for a in sys.argv[1:]))
