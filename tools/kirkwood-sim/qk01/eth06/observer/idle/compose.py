# SPDX-License-Identifier: GPL-3.0-or-later
"""Compose disposable guest copies of the r5 root. No mounts or host device access."""
import hashlib
import ipaddress
from pathlib import Path
import subprocess as sp
import shutil
import sys
import os

here=Path(__file__).resolve().parent
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def main():
    out=Path(sys.argv[1]).resolve()
    src=Path(os.environ["P1"])
    if sha(src)!="6a9f0aadd4c1ed30c0a9de9a3bcce8a3084ac2e90ab296bca440abb377db8b1e":
        raise RuntimeError("p1")
    out.mkdir(mode=0o700)
    image=out/"base.ext4"
    shutil.copyfile(src,image)
    def run(*args):
        sp.run(args,cwd=out,check=True)
    # The production web policy requires a private IPv4 LAN. No external NIC.
    net=ipaddress.IPv4Network(os.environ["QK_IDLE_CIDR"])
    if net.prefixlen!=24 or not any(net.subnet_of(ipaddress.IPv4Network((b,n)))
                                    for b,n in ((0x0a000000,8),(0xac100000,12),(0xc0a80000,16))):
        raise ValueError("use a synthetic RFC1918 /24")
    def fixture(name):
        return (here/name).read_text().replace("@QK_ADDR@",str(net[2])).replace("@QK_NET@",str(net))
    (out/"drive.c").write_text(fixture("drive.c"))
    run(os.environ["CC"],"-static","-Os","-s","-Wall","-Wextra","-Werror","drive.c","-o","run")
    run("openssl","req","-nodes","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
        "-subj","/CN=qk.invalid","-days","1","-keyout","key","-out","crt")

    edits=[]
    def add(source,path,mode="755",replace=False):
        if replace: edits.append("rm "+path)
        edits.extend([f"write {source} {path}",f"set_inode_field {path} mode 0100{mode}"])
    def text(path):
        return sp.check_output(["debugfs","-R","cat "+path,src],stderr=sp.DEVNULL).decode()
    thermal="/usr/libexec/revival/thermal/thermal-checkpoint.sh"
    topology="/usr/lib/revival/storage-topology.sh"
    for storage in (True,False):
        body=text(thermal).replace("! uart1_ready","! [ -c /dev/ttyS1 ]").replace("6.12.119-lcd-lab-","6.12.119|6.12.119-lcd-lab-")
        if not storage:
            body=body.replace("[ -x /usr/sbin/revival-storage-health ]","[ -x /qk-disabled ]")
        f="thermal"+str(int(storage))
        (out/f).write_text(body)
        add(f,thermal if storage else thermal+".solo",replace=storage)
    (out/"topo").write_text(text(topology).replace('$proc/self/mountinfo','/run/md.mount'))
    add("topo",topology,"644",True)
    add("run","/usr/sbin/smartctl",replace=True)
    add("run","/qk-run")
    state="/usr/sbin/revival-state"
    (out/"state").write_text(text(state).replace("/proc/self/mountinfo","/run/state.mount"))
    add("state",state,replace=True)
    for f in ("key","crt"):
        add(f,"/qk."+f,"600")
    for f in ("web","init","nfs","end","extras"):
        if f=="web" and "--auto" in sys.argv[2:]:
            web=fixture("web.sh").split("while kill -0")[0]
            prod=text("/usr/libexec/revival-observer/revival-observer-auto")
            hot=prod[prod.index("    while kill -0"):prod.index("    detach\n",prod.index("    while kill -0"))]
            (out/"auto").write_text(web+fixture("auto.sh")+hot+"exit 1\n")
            add("auto","/qk-web")
        else:
            (out/(f+".sh")).write_text(fixture(f+".sh"))
            add(f+".sh","/qk-"+f)
    add(out.parent/"module/meter.ko","/qk.ko","600")
    (out/"edits").write_text("\n".join(edits)+"\n")
    run("debugfs","-w","-f","edits",image)
    run("e2fsck","-fn",image)

if __name__=="__main__":
    os.umask(0o077)
    main()
