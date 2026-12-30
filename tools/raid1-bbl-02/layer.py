"""Construct an isolated unsigned BBL-02 p1 from the exact BBL-01 + LCD layer."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess as sp
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"raid1-bbl-01"))
from compose import H3, attributes, require, sha, verify_tree
from image_ext4 import read_checked

INPUT = "2dbe2c52c5c21eb3ade86d76ad8b437a37fbd554ca72ee1824c2f8e4efd19a40"
MANIFEST = "e6265a919a071811226214dfa2d8554f728eb60eda12847800feda1abdbe1fa0"
HELPER = "/usr/libexec/revival/storage-bbl-meta"
FILES = sorted("/usr/"+prefix+"/"+name for prefix,names in {
    "share/revival-observer/public": "index.html storage.css view-layout.js view-storage-recovery.js",
    "libexec/revival": "storage-bbl-meta storage-layout-managed storage-layout",
}.items() for name in names.split())


def compose(base,h3,ref,new,out):
    info = base/"p1.json"
    src = base/"candidate.ext4"
    require(sha(info)==MANIFEST and sha(src)==INPUT, "input")
    for path,pin in H3.items():
        require(sha(h3/path)==pin,path)
    old = json.loads(info.read_text())
    require(old["p1"]==INPUT and old["changed_files"]==["/usr/libexec/revival/chassis/a125-monitor.lua"] and
            set(old["changed_files"]).isdisjoint(FILES), "BBL01 LCD")
    before = verify_tree(src)
    for k,v in old["files"].items():
        require(before.get(k)==v,k)
    def stage(p):
        return {"/"+str(f.relative_to(p)):sha(f) for f in p.rglob("*") if f.is_file()}
    orig, now = stage(ref), stage(new)
    require(HELPER not in before and HELPER not in orig and orig.keys()|{HELPER}==now.keys(), "staging inventory")
    delta = {k:v for k,v in now.items() if orig.get(k)!=v}
    require(sorted(delta)==FILES,sorted(set(delta)^set(FILES)))
    out.mkdir(mode=0o700)
    image = out/"candidate.ext4"
    data = src.read_bytes()
    stamp = str(struct.unpack_from("<I",data,1024+48)[0])
    with image.open("xb") as f:
        f.write(data)
    batch = []
    for k in FILES:
        mode = "0755"
        if k != HELPER:
            require(before[k]==orig[k],k)
            mode = attributes(src,k)
            batch.append("rm "+k)
        batch += ["write ."+k+" "+k,"sif "+k+" mode 010"+mode]
        for field in ("atime","ctime","mtime","crtime"):
            batch += [f"sif {k} {field} @{stamp}",f"sif {k} {field}_extra 0"]
    p = sp.run(["debugfs","-w","-f","-",image], cwd=new,input="\n".join(batch)+"\n",
               text=True,capture_output=True,check=True,env=dict(os.environ,E2FSPROGS_FAKE_TIME=stamp,TZ="UTC",LC_ALL="C"))
    require(len(p.stderr.splitlines())==1,p.stderr)
    sp.run(["e2fsck","-fn",image],check=True,stdout=sp.DEVNULL)
    after = verify_tree(image)
    require(after==before|delta,"unexpected tree delta")
    policy = "/usr/lib/revival/storage-protection.sh"
    read_checked(image, policy, before[policy])
    for k in FILES:
        require(("0755" if k==HELPER else attributes(src,k))==attributes(image,k),k)
    post = image.read_bytes()
    require(len(post)==len(data)==128<<20,"length")
    blocks = [i for i in range(0,len(data),4096) if data[i:i+4096]!=post[i:i+4096]]
    restore = bytearray(post)
    for i in blocks:
        restore[i:i+4096] = data[i:i+4096]
    require(hashlib.sha256(restore).hexdigest()==INPUT and sha(src)==INPUT,"return")
    report = dict(variant="RAID1-BBL-02",p1=sha(image),source=INPUT,rollback=INPUT,
                  kernel=old["kernel"],fdt=old["fdt"],modules=old["modules"],h3=H3,
                  files=old["files"]|delta,changed_files=FILES,changed_blocks=len(blocks),
                  source_files={k:orig.get(k) for k in FILES}, entries=len(after), signed_for_device=False)
    (out/"p1.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(report["p1"],len(blocks),len(after))


if __name__=="__main__":
    os.umask(0o077)
    compose(*(Path(a).resolve() for a in sys.argv[1:]))
